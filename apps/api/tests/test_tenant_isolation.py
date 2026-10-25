"""Row-Level Security on tenant tables, checked directly as the app role (ARCHITECTURE §11.3)."""

from __future__ import annotations

import re
from urllib.parse import unquote

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from app.modules.identity.email import MemoryEmailSender


async def _signup(api: AsyncClient, outbox: MemoryEmailSender, email: str, org: str) -> None:
    body = {
        "email": email,
        "password": "a long enough passphrase",
        "name": org,
        "organization_name": org,
        "organization_type": "mfb",
    }
    assert (await api.post("/api/v1/auth/signup", json=body)).status_code == 202
    token = unquote(re.search(r"\?token=(\S+)", outbox.sent[-1].body).group(1))  # type: ignore[union-attr]
    assert (await api.post("/api/v1/auth/verify-email", json={"token": token})).status_code == 204


async def _ids(api: AsyncClient, email: str) -> tuple[str, str]:
    session = (
        await api.post(
            "/api/v1/auth/login", json={"email": email, "password": "a long enough passphrase"}
        )
    ).json()
    return session["user"]["id"], session["organization"]["organization_id"]


async def _as(conn: AsyncConnection, *, org: str = "", user: str = "") -> None:
    await conn.execute(
        text("SELECT set_config('app.org_id', :o, true), set_config('app.user_id', :u, true)"),
        {"o": org, "u": user},
    )


async def _visible(conn: AsyncConnection) -> tuple[set[str], set[str]]:
    orgs = {r[0] for r in await conn.execute(text("SELECT id FROM tenant.organizations"))}
    members = {r[0] for r in await conn.execute(text("SELECT org_id FROM tenant.memberships"))}
    return orgs, members


async def test_rls_isolates_organizations(
    api: AsyncClient, outbox: MemoryEmailSender, app_db_url: str
) -> None:
    await _signup(api, outbox, "a@one.example", "First MFB")
    await _signup(api, outbox, "b@two.example", "Second MFB")
    user_a, org_a = await _ids(api, "a@one.example")
    user_b, org_b = await _ids(api, "b@two.example")

    engine = create_async_engine(app_db_url)  # tt_app: RLS applies
    try:
        async with engine.begin() as conn:
            assert await _visible(conn) == (set(), set())  # no context: fails closed
        async with engine.begin() as conn:
            await _as(conn, org=org_a)
            assert await _visible(conn) == ({org_a}, {org_a})
        async with engine.begin() as conn:
            await _as(conn, user=user_b)
            assert await _visible(conn) == ({org_b}, {org_b})

        # Writing into another organization is refused by the policy's WITH CHECK.
        async with engine.connect() as conn:
            trans = await conn.begin()
            await _as(conn, org=org_a)
            with pytest.raises(DBAPIError, match="row-level security"):
                await conn.execute(
                    text(
                        "INSERT INTO tenant.memberships (org_id, user_id, role) VALUES (:o, :u, 'viewer')"
                    ),
                    {"o": org_b, "u": user_a},
                )
            await trans.rollback()
    finally:
        await engine.dispose()


async def test_app_role_cannot_bypass_rls(app_db_url: str) -> None:
    engine = create_async_engine(app_db_url)
    try:
        async with engine.connect() as conn:
            row = (
                await conn.execute(
                    text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
                )
            ).one()
            assert row == (False, False)
            forced = await conn.execute(
                text(
                    "SELECT relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE n.nspname = 'tenant' AND c.relforcerowsecurity"
                )
            )
            assert {r[0] for r in forced} == {"organizations", "memberships", "api_keys"}
    finally:
        await engine.dispose()
