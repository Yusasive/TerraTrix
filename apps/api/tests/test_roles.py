"""Role matrix (ARCHITECTURE §12.2) and isolation of the report and billing tables (M1-C2)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, get_args

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.modules.identity.schemas import Role
from app.modules.tenancy.roles import ROLE_CAPABILITIES, ROLES, Capability, has, scopes_for

MigratorSql = Callable[..., Awaitable[None]]
KANO = {"latitude": 12.000123, "longitude": 8.520456, "crop_type": "maize"}

# The table of §12.2, written out independently of the module under test.
# Columns: owner, admin, risk_manager, credit_officer, developer, viewer.
MATRIX: dict[Capability, str] = {
    Capability.REPORTS_CREATE_LIVE: "1111" + "00",
    Capability.REPORTS_CREATE_TEST: "1111" + "10",
    Capability.REPORTS_VIEW: "111111",
    Capability.COORDINATES_VIEW: "111000",
    Capability.BATCH_UPLOAD: "111110",
    Capability.PORTFOLIO_VIEW: "111001",
    Capability.POLICY_EDIT: "111000",
    Capability.KEYS_MANAGE: "110000",
    Capability.KEYS_MANAGE_TEST: "110010",
    Capability.WEBHOOKS_MANAGE: "110010",
    Capability.MEMBERS_MANAGE: "110000",
    Capability.USAGE_VIEW: "111010",
    Capability.AUDIT_EXPORT: "110000",
    Capability.COMPLIANCE_MANAGE: "110000",
    Capability.ORG_DELETE: "100000",
}
ORDER = ("owner", "admin", "risk_manager", "credit_officer", "developer", "viewer")


def test_roles_match_the_schema_and_the_matrix_covers_every_capability() -> None:
    assert set(ROLES) == set(get_args(Role)) == set(ORDER)
    assert set(MATRIX) == set(Capability)


@pytest.mark.parametrize("role", ORDER)
def test_role_capabilities_match_section_12_2(role: str) -> None:
    expected = {cap for cap, row in MATRIX.items() if row[ORDER.index(role)] == "1"}
    assert set(ROLE_CAPABILITIES[role]) == expected


def test_unknown_or_missing_role_has_nothing() -> None:
    assert not has(None, Capability.REPORTS_VIEW)
    assert not has("intern", Capability.REPORTS_VIEW)
    assert scopes_for("intern") == frozenset()


def test_user_scopes() -> None:
    assert scopes_for("viewer") == {"reports:read"}
    assert scopes_for("credit_officer") == {"reports:write", "reports:read", "batch:write"}
    # Developers write through test keys, not their live session.
    assert "reports:write" not in scopes_for("developer")
    assert {"reports:read", "usage:read", "batch:write"} <= scopes_for("developer")
    assert scopes_for("risk_manager") == scopes_for("owner")


async def _login_as(
    api: AsyncClient, owner: dict[str, str], migrator_sql: MigratorSql, role: str
) -> dict[str, str]:
    await migrator_sql(
        "UPDATE tenant.memberships SET role = :r WHERE user_id = :u", r=role, u=owner["user_id"]
    )
    session = (
        await api.post(
            "/api/v1/auth/login",
            json={"email": "owner@first.example", "password": "a long enough passphrase"},
        )
    ).json()
    return {"Authorization": f"Bearer {session['access_token']}"}


@pytest.mark.parametrize(
    ("role", "creates", "lists", "manages_keys"),
    [
        ("owner", 201, 200, 200),
        ("admin", 201, 200, 200),
        ("risk_manager", 201, 200, 403),
        ("credit_officer", 201, 200, 403),
        ("developer", 403, 200, 200),
        ("viewer", 403, 200, 403),
    ],
)
async def test_endpoints_enforce_the_matrix(
    api: AsyncClient,
    owner: dict[str, str],
    published: str,
    migrator_sql: MigratorSql,
    role: str,
    creates: int,
    lists: int,
    manages_keys: int,
) -> None:
    headers = await _login_as(api, owner, migrator_sql, role)
    assert (
        await api.post("/api/v1/risk-report", json=KANO, headers=headers)
    ).status_code == creates
    assert (await api.get("/api/v1/risk-reports", headers=headers)).status_code == lists
    assert (await api.get("/api/v1/api-keys", headers=headers)).status_code == manages_keys


async def test_developer_builds_with_test_keys(
    api: AsyncClient, owner: dict[str, str], published: str, migrator_sql: MigratorSql
) -> None:
    headers = await _login_as(api, owner, migrator_sql, "developer")
    key = (
        await api.post(
            "/api/v1/api-keys", json={"label": "dev", "environment": "test"}, headers=headers
        )
    ).json()["key"]
    resp = await api.post(
        "/api/v1/risk-report", json=KANO, headers={"Authorization": f"Bearer {key}"}
    )
    assert resp.status_code == 201
    assert resp.json()["data"]["livemode"] is False


async def test_forbidden_error_names_the_missing_scope(
    api: AsyncClient, owner: dict[str, str], published: str, migrator_sql: MigratorSql
) -> None:
    headers = await _login_as(api, owner, migrator_sql, "viewer")
    resp = await api.post("/api/v1/risk-report", json=KANO, headers=headers)
    assert resp.status_code == 403
    assert resp.json()["error_code"] == "insufficient_scope"


# --- Row-Level Security on the tables added after the tenancy core ---------------------

REPORT_TABLES = ("reports.risk_reports", "reports.report_requests", "billing.usage_events")


async def test_report_tables_are_isolated_between_organizations(
    api: AsyncClient, owner: dict[str, str], published: str, app_db_url: str
) -> None:
    auth: dict[str, Any] = {"Authorization": f"Bearer {owner['access_token']}"}
    key = (await api.post("/api/v1/api-keys", json={"label": "k"}, headers=auth)).json()["key"]
    resp = await api.post(
        "/api/v1/risk-report", json=KANO, headers={"Authorization": f"Bearer {key}"}
    )
    assert resp.status_code == 201

    engine = create_async_engine(app_db_url)
    try:
        for table in REPORT_TABLES:
            async with engine.begin() as conn:  # no context: fails closed
                assert (await conn.execute(text(f"SELECT count(*) FROM {table}"))).scalar() == 0
            async with engine.begin() as conn:  # another organization sees nothing
                await conn.execute(text("SELECT set_config('app.org_id', 'org_other', true)"))
                assert (await conn.execute(text(f"SELECT count(*) FROM {table}"))).scalar() == 0
            async with engine.begin() as conn:  # the owner sees its own rows
                await conn.execute(
                    text("SELECT set_config('app.org_id', :o, true)"), {"o": owner["org_id"]}
                )
                assert (await conn.execute(text(f"SELECT count(*) FROM {table}"))).scalar() == 1
        async with engine.connect() as conn:
            forced = await conn.execute(
                text(
                    "SELECT n.nspname || '.' || c.relname FROM pg_class c "
                    "JOIN pg_namespace n ON n.oid = c.relnamespace "
                    "WHERE c.relforcerowsecurity AND n.nspname IN ('reports', 'billing')"
                )
            )
            assert {r[0] for r in forced} == set(REPORT_TABLES)
    finally:
        await engine.dispose()
