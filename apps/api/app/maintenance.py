"""Scheduled maintenance tasks: `python -m app.maintenance purge` (ARCHITECTURE §10.5).

Run by the scheduler (EventBridge in AWS, cron locally). Exits 0 on success.
"""

from __future__ import annotations

import argparse
import asyncio

from app.core.config import get_settings
from app.core.db import create_engine, create_sessionmaker
from app.core.logging import configure_logging
from app.core.sentry import init_sentry
from app.modules.privacy.purge import purge_expired_coordinates


async def _purge() -> int:
    settings = get_settings()
    configure_logging(settings.log_level, json=settings.log_json)
    init_sentry(settings)
    engine = create_engine(settings)
    try:
        result = await purge_expired_coordinates(create_sessionmaker(engine))
    finally:
        await engine.dispose()
    print(f"purged {result.rows_deleted} rows in {result.batches} batches")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="app.maintenance")
    parser.add_argument("task", choices=["purge"])
    parser.parse_args(argv)
    return asyncio.run(_purge())


if __name__ == "__main__":
    raise SystemExit(main())
