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

  --url   the database OWNER's URL (default: the local docker compose database)
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "apps" / "api")]

DEFAULT_URL = "postgresql+asyncpg://terratrix:terratrix@localhost:5433/terratrix"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=DEFAULT_URL)
    args = parser.parse_args()
    if "onrender.com" in args.url or "render.com" in args.url:
        print("refusing to seed invented data into a Render database", file=sys.stderr)
        return 1

    import tests.conftest as seed  # the API suite's fixture data

    seed.MIGRATOR_URL = args.url.replace("postgresql://", "postgresql+asyncpg://")
    asyncio.run(seed._seed_reference())
    print(f"seeded data version {seed.TEST_DV!r} and made it active in {args.url.split('@')[-1]}")
    print("try: Kano 12.0, 8.52 (all three hazards), Mokwa 11.0, 6.0 (low confidence)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
