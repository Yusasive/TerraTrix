#!/usr/bin/env python3
"""Load a tiny published data version so a fresh checkout can create reports: `uv run python scripts/seed_dev_data.py`.

The real data (a full Nigeria version) needs the pipeline and days of downloads. This seeds the same
small, made-up version the API test suite uses (api/tests/conftest.py, so there is one source of
truth and it is exercised by the tests): maize, MAIN planting window, a handful of H3 cells.

  Kano            12.00, 8.52   drought, flood, heat, rainfall agreement -> composite, confidence, recommendation
  Kaduna (split)   9.00, 7.50   drought only (reports say flood and heat are not available)
  Kaduna (middle) 10.00, 8.00   drought and flood, no heat
  Niger (Mokwa)   11.00, 6.00   all three, rainfall sources disagree -> low confidence, manual review

Anywhere else in Nigeria answers "outside the current coverage area", which is the correct answer
for a database with only these cells. The scores are invented: never use this in a deployed environment.

It also creates two ready-made accounts in one organization, already email-verified, so you can sign in
without the sign-up and email steps (see DEV_ACCOUNTS below, and the README). Their passwords are public:
the script refuses to run against any database that is not on this machine.

  --url         the database OWNER's URL (default: the local docker compose database)
  --users-only  create or reset the accounts only, and leave the data version alone (use this on a database
                that already holds real published data: seeding the data would make the tiny version active)
  --no-users    seed the data version only
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "apps" / "api")]

DEFAULT_URL = "postgresql+asyncpg://terratrix:terratrix@localhost:5433/terratrix"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "host.docker.internal"}

# Public on purpose: these only ever exist in a database on your own machine.
DEV_PASSWORD = "TerraTrix-Dev-2026"  # noqa: S105 (public on purpose, local databases only)
DEV_ORG = ("Demo Microfinance Bank", "mfb")
DEV_ACCOUNTS = (
    ("owner@example.com", "Demo Owner", "owner"),  # everything: reports, API keys, usage
    ("viewer@example.com", "Demo Viewer", "viewer"),  # can look, cannot create reports
)


async def seed_accounts(url: str) -> None:
    """Create the demo organization and accounts, or reset them if they already exist (idempotent)."""
    import asyncpg

    from app.core.ids import IdPrefix, new_id
    from app.modules.identity.passwords import hash_password

    conn = await asyncpg.connect(url.replace("postgresql+asyncpg://", "postgresql://"))
    try:
        async with conn.transaction():
            org_id = None
            for email, name, role in DEV_ACCOUNTS:
                user_id = await conn.fetchval("SELECT id FROM tenant.users WHERE email = $1", email)
                password_hash = hash_password(DEV_PASSWORD)
                if user_id is None:
                    user_id = new_id(IdPrefix.USER)
                    await conn.execute(
                        "INSERT INTO tenant.users (id, email, name, password_hash, email_verified_at, "
                        "password_changed_at) VALUES ($1, $2, $3, $4, now(), now())",
                        user_id, email, name, password_hash,
                    )  # fmt: skip
                else:  # run again to reset a changed password or an unverified account
                    await conn.execute(
                        "UPDATE tenant.users SET name = $2, password_hash = $3, "
                        "email_verified_at = coalesce(email_verified_at, now()), password_changed_at = now() "
                        "WHERE id = $1",
                        user_id, name, password_hash,
                    )  # fmt: skip
                # Organizations and memberships have forced Row-Level Security: act as the user first.
                await conn.execute("SELECT set_config('app.user_id', $1, true)", user_id)
                existing = await conn.fetchval(
                    "SELECT org_id FROM tenant.memberships WHERE user_id = $1 LIMIT 1", user_id
                )
                if org_id is None:
                    org_id = existing
                if org_id is None:
                    org_id = new_id(IdPrefix.ORGANIZATION)
                    await conn.execute("SELECT set_config('app.org_id', $1, true)", org_id)
                    await conn.execute(
                        "INSERT INTO tenant.organizations (id, name, type) VALUES ($1, $2, $3)",
                        org_id, *DEV_ORG,
                    )  # fmt: skip
                if existing is None:
                    await conn.execute("SELECT set_config('app.org_id', $1, true)", org_id)
                    await conn.execute(
                        "INSERT INTO tenant.memberships (org_id, user_id, role) VALUES ($1, $2, $3)",
                        org_id, user_id, role,
                    )  # fmt: skip
                else:
                    await conn.execute("SELECT set_config('app.org_id', $1, true)", existing)
                    await conn.execute(
                        "UPDATE tenant.memberships SET role = $3 WHERE org_id = $1 AND user_id = $2",
                        existing, user_id, role,
                    )  # fmt: skip
    finally:
        await conn.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=DEFAULT_URL)
    parser.add_argument("--users-only", action="store_true")
    parser.add_argument("--no-users", action="store_true")
    args = parser.parse_args()
    if args.users_only and args.no_users:
        parser.error("--users-only and --no-users cancel each other out")
    host = urlparse(args.url.replace("postgresql+asyncpg://", "postgresql://")).hostname
    if host not in LOCAL_HOSTS:
        print(
            f"refusing to seed {host!r}: invented data and public passwords belong on this machine only",
            file=sys.stderr,
        )
        return 1
    where = args.url.split("@")[-1]
    url = args.url.replace("postgresql://", "postgresql+asyncpg://")

    if not args.users_only:
        import tests.conftest as seed  # the API suite's fixture data

        seed.MIGRATOR_URL = url
        asyncio.run(seed._seed_reference())
        print(f"seeded data version {seed.TEST_DV!r} and made it active in {where}")
        print("try: Kano 12.0, 8.52 (all three hazards), Mokwa 11.0, 6.0 (low confidence)")
    if not args.no_users:
        asyncio.run(seed_accounts(url))
        print(f"accounts ready in {where} (password for both: {DEV_PASSWORD})")
        for email, _, role in DEV_ACCOUNTS:
            print(f"  {email:<20} {role}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
