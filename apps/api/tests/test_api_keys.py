"""API keys: management, authentication, scopes, DPA rule, rate limit, quota (M1-C3)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from redis.asyncio import Redis

from app.modules.access.keys import generate_key, looks_like_key
from app.modules.access.limits import QuotaCounter, TokenBucket, plan_limits

MigratorSql = Callable[..., Awaitable[None]]


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _create(api: AsyncClient, owner: dict[str, str], **body: object) -> dict[str, object]:
    resp = await api.post(
        "/api/v1/api-keys", json={"label": "LMS", **body}, headers=_bearer(owner["access_token"])
    )
    assert resp.status_code == 201, resp.text
    data: dict[str, object] = resp.json()
    return data


def test_key_format() -> None:
    key, prefix, digest = generate_key("live")
    assert key.startswith("tt_live_")
    assert len(key) == len("tt_live_") + 43
    assert prefix == key[:12]
    assert len(digest) == 32
    assert looks_like_key(key) == "live"
    assert looks_like_key("tt_live_short") is None
    assert generate_key("test")[0] != generate_key("test")[0]


async def test_create_shows_key_once_and_lists_prefix_only(
    api: AsyncClient, owner: dict[str, str]
) -> None:
    created = await _create(api, owner, label="Loan system (test)")
    key = str(created["key"])
    assert key.startswith("tt_test_")
    assert created["prefix"] == key[:12]
    assert created["scopes"] == ["batch:write", "reports:read", "reports:write"]

    listed = (await api.get("/api/v1/api-keys", headers=_bearer(owner["access_token"]))).json()[
        "data"
    ]
    assert len(listed) == 1
    assert "key" not in listed[0]
    assert listed[0]["prefix"] == created["prefix"]


async def test_key_authenticates_and_sends_rate_limit_headers(
    api: AsyncClient, owner: dict[str, str]
) -> None:
    key = str((await _create(api, owner))["key"])
    resp = await api.get("/api/v1/crops", headers=_bearer(key))
    assert resp.status_code == 200
    assert resp.headers["RateLimit-Limit"] == "60"  # sandbox key
    assert int(resp.headers["RateLimit-Remaining"]) == 59

    listed = (await api.get("/api/v1/api-keys", headers=_bearer(owner["access_token"]))).json()[
        "data"
    ]
    assert listed[0]["last_used_at"] is not None


async def test_revoked_key_stops_working_immediately(
    api: AsyncClient, owner: dict[str, str]
) -> None:
    created = await _create(api, owner)
    key = str(created["key"])
    assert (await api.get("/api/v1/crops", headers=_bearer(key))).status_code == 200  # now cached
    resp = await api.delete(
        f"/api/v1/api-keys/{created['id']}", headers=_bearer(owner["access_token"])
    )
    assert resp.status_code == 204
    after = await api.get("/api/v1/crops", headers=_bearer(key))
    assert after.status_code == 401
    assert after.json()["error_code"] == "invalid_api_key"


async def test_unknown_key_rejected(api: AsyncClient, owner: dict[str, str]) -> None:
    fake, _, _ = generate_key("test")
    resp = await api.get("/api/v1/crops", headers=_bearer(fake))
    assert resp.status_code == 401
    assert resp.json()["error_code"] == "invalid_api_key"


async def test_live_key_needs_signed_dpa(
    api: AsyncClient, owner: dict[str, str], migrator_sql: MigratorSql
) -> None:
    resp = await api.post(
        "/api/v1/api-keys",
        json={"label": "Live", "environment": "live"},
        headers=_bearer(owner["access_token"]),
    )
    assert resp.status_code == 403
    assert resp.json()["error_code"] == "dpa_required"

    await migrator_sql(
        "UPDATE tenant.organizations SET dpa_signed_at = now() WHERE id = :o", o=owner["org_id"]
    )
    live = await _create(api, owner, label="Live", environment="live")
    resp = await api.get("/api/v1/crops", headers=_bearer(str(live["key"])))
    assert resp.status_code == 200
    assert resp.headers["RateLimit-Limit"] == "120"  # pilot plan


async def test_roles_and_scopes(
    api: AsyncClient, owner: dict[str, str], migrator_sql: MigratorSql
) -> None:
    # A viewer cannot manage keys at all.
    await migrator_sql(
        "UPDATE tenant.memberships SET role = 'viewer' WHERE user_id = :u", u=owner["user_id"]
    )
    # Role is read at login, so take a fresh session.
    session = (
        await api.post(
            "/api/v1/auth/login",
            json={"email": "owner@first.example", "password": "a long enough passphrase"},
        )
    ).json()
    resp = await api.post(
        "/api/v1/api-keys", json={"label": "x"}, headers=_bearer(session["access_token"])
    )
    assert resp.status_code == 403
    assert resp.json()["error_code"] == "forbidden"


async def test_developer_can_create_test_keys_only(
    api: AsyncClient, owner: dict[str, str], migrator_sql: MigratorSql
) -> None:
    await migrator_sql(
        "UPDATE tenant.memberships SET role = 'developer' WHERE user_id = :u", u=owner["user_id"]
    )
    await migrator_sql(
        "UPDATE tenant.organizations SET dpa_signed_at = now() WHERE id = :o", o=owner["org_id"]
    )
    session = (
        await api.post(
            "/api/v1/auth/login",
            json={"email": "owner@first.example", "password": "a long enough passphrase"},
        )
    ).json()
    dev = {"access_token": session["access_token"]}
    assert (await _create(api, dev, label="dev test"))["environment"] == "test"
    resp = await api.post(
        "/api/v1/api-keys",
        json={"label": "dev live", "environment": "live"},
        headers=_bearer(dev["access_token"]),
    )
    assert resp.status_code == 403


async def test_other_organizations_keys_are_invisible(
    api: AsyncClient, owner: dict[str, str], migrator_sql: MigratorSql
) -> None:
    created = await _create(api, owner)
    # A second organization cannot see or revoke the first one's key.
    await migrator_sql(
        "INSERT INTO tenant.organizations (id, name, type) VALUES ('org_other', 'Other MFB', 'mfb')"
    )
    await migrator_sql(
        "INSERT INTO tenant.memberships (org_id, user_id, role) VALUES ('org_other', :u, 'owner')",
        u=owner["user_id"],
    )
    session = (
        await api.post(
            "/api/v1/auth/login",
            json={
                "email": "owner@first.example",
                "password": "a long enough passphrase",
                "organization_id": "org_other",
            },
        )
    ).json()
    other = _bearer(session["access_token"])
    assert (await api.get("/api/v1/api-keys", headers=other)).json()["data"] == []
    resp = await api.delete(f"/api/v1/api-keys/{created['id']}", headers=other)
    assert resp.status_code == 404


@pytest.mark.parametrize(("scopes", "status"), [(["reports:read"], 201), ([], 422)])
async def test_scope_choice(
    api: AsyncClient, owner: dict[str, str], scopes: list[str], status: int
) -> None:
    resp = await api.post(
        "/api/v1/api-keys",
        json={"label": "ro", "scopes": scopes},
        headers=_bearer(owner["access_token"]),
    )
    assert resp.status_code == status


async def test_host_rule_for_keys(api: AsyncClient, owner: dict[str, str]) -> None:
    key = str((await _create(api, owner))["key"])
    settings = api._transport.app.state.identity.settings  # type: ignore[attr-defined]
    settings.live_api_hosts = ["api.terratrix.io"]
    settings.sandbox_api_hosts = ["sandbox.api.terratrix.io"]
    try:
        wrong = await api.get("/api/v1/crops", headers={**_bearer(key), "Host": "api.terratrix.io"})
        assert wrong.status_code == 401
        assert "sandbox.api.terratrix.io" in wrong.json()["detail"]
        right = await api.get(
            "/api/v1/crops", headers={**_bearer(key), "Host": "sandbox.api.terratrix.io"}
        )
        assert right.status_code == 200
    finally:
        settings.live_api_hosts = []
        settings.sandbox_api_hosts = []


# --- limits (Redis only) -----------------------------------------------------------


async def test_token_bucket_limits_and_retry_after(clean_db: None) -> None:
    redis = Redis.from_url("redis://localhost:6379/15")
    try:
        bucket = TokenBucket(redis)
        decisions = [await bucket.take("key_bucket", 5) for _ in range(6)]
        assert [d.allowed for d in decisions] == [True] * 5 + [False]
        assert decisions[0].remaining == 4
        last = decisions[-1]
        assert last.headers()["Retry-After"] == str(last.retry_after)
        assert 1 <= last.retry_after <= 12  # one token refills every 12 s at 5/min
    finally:
        await redis.aclose()


async def test_quota_counter(clean_db: None) -> None:
    redis = Redis.from_url("redis://localhost:6379/15")
    try:
        quota = QuotaCounter(redis)
        now = datetime(2026, 11, 3, tzinfo=UTC)
        assert [await quota.consume("org_q", 2, now=now) for _ in range(3)] == [True, True, False]
        assert await quota.used("org_q", now=now) == 2  # the refused report is not counted
        assert await quota.consume("org_q", 2, now=datetime(2026, 12, 1, tzinfo=UTC))  # new month
        assert await quota.consume("org_q", None, now=now)  # no cap
    finally:
        await redis.aclose()


def test_plan_limits() -> None:
    assert plan_limits("pilot", None) == (120, 1000)
    assert plan_limits("pilot", 250) == (120, 250)
    assert plan_limits("portfolio", None) == (300, None)
    assert plan_limits("unknown", None) == (120, 1000)
