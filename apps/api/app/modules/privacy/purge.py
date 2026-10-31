"""Hard-delete exact coordinates once their retention period has passed (ARCHITECTURE §10.5, §18).

Reports keep their cell, scores and payload; only the encrypted coordinates and their
wrapped data key go. Reads fall back to the H3 cell centroid afterwards.

The job runs across tenants. It does so through the `purge_expired_*` RLS policies, which
only match rows already past `purge_after` while `app.maintenance` is 'purge'.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.db import system_transaction

log = structlog.get_logger(__name__)

BATCH_SIZE = 10_000
TASK = "purge_coordinates"


@dataclass(frozen=True)
class PurgeResult:
    rows_deleted: int
    batches: int
    oldest_purge_after: datetime | None


async def purge_expired_coordinates(
    sessions: async_sessionmaker[AsyncSession],
    *,
    batch_size: int = BATCH_SIZE,
    max_batches: int | None = None,
) -> PurgeResult:
    """Delete expired `report_requests` in batches, then write one audit row with the counts."""
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    deleted = batches = 0
    oldest: datetime | None = None
    while max_batches is None or batches < max_batches:
        async with system_transaction(sessions) as session:
            await session.execute(text("SELECT set_config('app.maintenance', 'purge', true)"))
            rows = (
                await session.execute(
                    text(
                        "DELETE FROM reports.report_requests WHERE report_id IN ("
                        "  SELECT report_id FROM reports.report_requests"
                        "  WHERE purge_after < now() ORDER BY purge_after"
                        "  LIMIT :n"
                        ") RETURNING purge_after"
                    ),
                    {"n": batch_size},
                )
            ).all()
        if not rows:
            break
        batches += 1
        deleted += len(rows)
        first = min(r[0] for r in rows)
        oldest = first if oldest is None else min(oldest, first)
    result = PurgeResult(deleted, batches, oldest)
    async with system_transaction(sessions) as session:
        await session.execute(
            text(
                "INSERT INTO audit.purge_log (task, rows_deleted, batches, oldest_purge_after) "
                "VALUES (:t, :d, :b, :o)"
            ),
            {"t": TASK, "d": deleted, "b": batches, "o": oldest},
        )
    log.info("coordinates_purged", rows=deleted, batches=batches)
    return result
