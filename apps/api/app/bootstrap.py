"""One-time database bootstrap for a managed Postgres that gives you a single user.

`python -m app.bootstrap` runs before the migrations (they grant privileges to roles that
must already exist). It is idempotent: it creates the application roles, sets their passwords
from the environment on every run (so rotating a password is a redeploy), and makes sure the
extensions exist. Run it as the database owner (TT_MIGRATOR_DATABASE_URL).

Roles (ARCHITECTURE §11.1):
  tt_app        the API: reads and writes tenant tables under Row-Level Security, never owns them
  tt_publisher  the pipeline's publish step: writes the reference (ref.*) tables only

Why not just use the owner: the schema forces Row-Level Security, but tt_app also lacks UPDATE
on reports (they are immutable) and any rights on ref.* beyond reads. The owner has everything,
so the API must not run as it.
"""

from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import Mapping

import asyncpg

from app.core.config import get_settings

EXTENSIONS = ("postgis", "pgcrypto", "citext")
# role name -> environment variable holding its password
ROLE_PASSWORDS = {"tt_app": "TT_DB_APP_PASSWORD", "tt_publisher": "TT_DB_PUBLISHER_PASSWORD"}


async def ensure_roles(conn: asyncpg.Connection, passwords: Mapping[str, str]) -> list[str]:
    """Create each role or reset its password, and let it connect. Returns the role names."""
    database = await conn.fetchval("SELECT current_database()")
    for role, password in passwords.items():
        if len(password) < 16:
            raise ValueError(f"the password for {role} must be at least 16 characters")
        exists = await conn.fetchval("SELECT 1 FROM pg_roles WHERE rolname = $1", role)
        verb = "ALTER" if exists else "CREATE"
        # format(%I, %L) quotes the identifier and the literal on the server: no string splicing.
        statement = await conn.fetchval(
            f"SELECT format('{verb} ROLE %I LOGIN PASSWORD %L', $1::text, $2::text)", role, password
        )
        await conn.execute(statement)
        await conn.execute(
            await conn.fetchval(
                "SELECT format('GRANT CONNECT ON DATABASE %I TO %I', $1::text, $2::text)",
                database,
                role,
            )
        )
    return list(passwords)


async def ensure_extensions(conn: asyncpg.Connection) -> None:
    for extension in EXTENSIONS:
        await conn.execute(f"CREATE EXTENSION IF NOT EXISTS {extension}")


async def main() -> int:
    passwords = {role: os.environ.get(var, "") for role, var in ROLE_PASSWORDS.items()}
    missing = [var for role, var in ROLE_PASSWORDS.items() if not passwords[role]]
    if missing:
        print(f"bootstrap: set {', '.join(missing)} first", file=sys.stderr)
        return 1
    dsn = str(get_settings().migrator_database_url).replace(
        "postgresql+asyncpg://", "postgresql://"
    )
    conn = await asyncpg.connect(dsn)
    try:
        await ensure_extensions(conn)
        try:
            roles = await ensure_roles(conn, passwords)
        except asyncpg.InsufficientPrivilegeError:
            print(
                "bootstrap: this database user cannot create roles. Create tt_app and tt_publisher "
                "yourself (docs/DEPLOY_RENDER.md, 'If the database refuses to create roles').",
                file=sys.stderr,
            )
            return 2
    finally:
        await conn.close()
    print(f"bootstrap: ready ({', '.join(roles)}; extensions {', '.join(EXTENSIONS)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
