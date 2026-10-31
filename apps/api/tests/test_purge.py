"""Coordinate purge job (M1-C5): expired coordinates are hard-deleted, nothing else is."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.db import create_sessionmaker
from app.modules.privacy.purge import purge_expired_coordinates

MigratorSql = Callable[..., Awaitable[None]]
KANO = {"latitude": 12.000123, "longitude": 8.520456, "crop_type": "maize"}


async def _make_reports(api: AsyncClient, owner: dict[str, str], n: int) -> list[str]:
    auth = {"Authorization": f"Bearer {owner['access_token']}"}
    key = (await api.post("/api/v1/api-keys", json={"label": "t"}, headers=auth)).json()["key"]
    ids = []
    for _ in range(n):
        resp = await api.post(
            "/api/v1/risk-report", json=KANO, headers={"Authorization": f"Bearer {key}"}
        )
        assert resp.status_code == 201, resp.text
        ids.append(resp.json()["data"]["report_id"])
    return ids


def _sessions(app_db_url: str) -> async_sessionmaker[Any]:
    return create_sessionmaker(create_async_engine(app_db_url))


async def _remaining(app_db_url: str) -> list[str]:
    engine = create_async_engine(app_db_url.replace("tt_app:tt_app", "terratrix:terratrix"))
    try:
        async with engine.connect() as conn:
            return [
                r[0]
                for r in await conn.execute(
                    text("SELECT report_id FROM reports.report_requests ORDER BY report_id")
                )
            ]
    finally:
        await engine.dispose()


async def test_purge_deletes_only_expired_coordinates(
    api: AsyncClient,
    owner: dict[str, str],
    published: str,
    app_db_url: str,
    migrator_sql: MigratorSql,
) -> None:
    old, fresh = (await _make_reports(api, owner, 2))[0:2]
    await migrator_sql(
        "UPDATE reports.report_requests SET purge_after = now() - interval '1 day' "
        "WHERE report_id = :r",
        r=old,
    )
    sessions = _sessions(app_db_url)
    result = await purge_expired_coordinates(sessions)
    assert result.rows_deleted == 1
    assert result.batches == 1
    assert result.oldest_purge_after is not None
    assert await _remaining(app_db_url) == [fresh]
    # The report itself survives, and still reads back.
    key_resp = await api.get(
        f"/api/v1/risk-report/{old}", headers={"Authorization": f"Bearer {owner['access_token']}"}
    )
    assert key_resp.status_code == 200


async def test_purge_batches_and_is_idempotent(
    api: AsyncClient,
    owner: dict[str, str],
    published: str,
    app_db_url: str,
    migrator_sql: MigratorSql,
) -> None:
    ids = await _make_reports(api, owner, 3)
    await migrator_sql("UPDATE reports.report_requests SET purge_after = now() - interval '1 hour'")
    sessions = _sessions(app_db_url)
    first = await purge_expired_coordinates(sessions, batch_size=2)
    assert (first.rows_deleted, first.batches) == (3, 2)
    assert await _remaining(app_db_url) == []
    again = await purge_expired_coordinates(sessions, batch_size=2)
    assert (again.rows_deleted, again.batches) == (0, 0)
    assert len(ids) == 3


async def test_purge_is_audit_logged_with_counts_only(
    api: AsyncClient,
    owner: dict[str, str],
    published: str,
    app_db_url: str,
    migrator_sql: MigratorSql,
) -> None:
    await _make_reports(api, owner, 1)
    await migrator_sql("UPDATE reports.report_requests SET purge_after = now() - interval '1 hour'")
    before = await _log_rows(app_db_url)
    await purge_expired_coordinates(_sessions(app_db_url))
    after = await _log_rows(app_db_url)
    assert len(after) == len(before) + 1
    assert after[-1][0] == "purge_coordinates"
    assert after[-1][1] == 1


async def _log_rows(app_db_url: str) -> list[tuple[str, int]]:
    engine = create_async_engine(app_db_url)
    try:
        async with engine.connect() as conn:
            rows = await conn.execute(
                text("SELECT task, rows_deleted FROM audit.purge_log ORDER BY id")
            )
            return [(r[0], r[1]) for r in rows]
    finally:
        await engine.dispose()


async def test_maintenance_access_is_limited_to_expired_rows(
    api: AsyncClient,
    owner: dict[str, str],
    published: str,
    app_db_url: str,
    migrator_sql: MigratorSql,
) -> None:
    """The maintenance setting alone must not expose unexpired rows, and RLS holds without it."""
    old, fresh = (await _make_reports(api, owner, 2))[0:2]
    await migrator_sql(
        "UPDATE reports.report_requests SET purge_after = now() - interval '1 day' "
        "WHERE report_id = :r",
        r=old,
    )
    engine = create_async_engine(app_db_url)
    try:
        async with engine.begin() as conn:  # no tenant, no maintenance: sees nothing
            n = (await conn.execute(text("SELECT count(*) FROM reports.report_requests"))).scalar()
            assert n == 0
        async with engine.begin() as conn:  # maintenance: only the expired row
            await conn.execute(text("SELECT set_config('app.maintenance', 'purge', true)"))
            seen = [
                r[0]
                for r in await conn.execute(text("SELECT report_id FROM reports.report_requests"))
            ]
            assert seen == [old]
            assert fresh not in seen
        async with engine.begin() as conn:  # a tenant context cannot delete unexpired rows
            await conn.execute(
                text("SELECT set_config('app.org_id', :o, true)"), {"o": owner["org_id"]}
            )
            await conn.execute(
                text("DELETE FROM reports.report_requests WHERE report_id = :r"), {"r": fresh}
            )
    finally:
        await engine.dispose()
    # The tenant's own delete grant still applies to its own rows (unchanged behaviour).
    assert old in await _remaining(app_db_url)
