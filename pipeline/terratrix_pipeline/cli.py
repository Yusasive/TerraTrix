"""Command line: `tt-pipeline <stage> ...` (ARCHITECTURE §8.2 local runs)."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from terratrix_pipeline.ingest import chirps
from terratrix_pipeline.prepare import aez
from terratrix_pipeline.regions import NIGERIA
from terratrix_scoring import load_calendars


def _years(value: str) -> range:
    first, _, last = value.partition("-")
    return range(int(first), int(last or first) + 1)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="tt-pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ingest-chirps", help="Download CHIRPS daily rainfall clipped to Nigeria")
    p.add_argument("--years", type=_years, required=True, help="e.g. 1996-2025")
    p.add_argument("--out", type=Path, default=Path("data/raw/chirps"))
    p.add_argument("--workers", type=int, default=8)

    p = sub.add_parser("build-aez", help="Agro-ecological zone map from CHIRPS rainfall")
    p.add_argument("--chirps", type=Path, default=Path("data/raw/chirps"))
    p.add_argument("--out", type=Path, default=Path("data/derived/aez"))
    p.add_argument("--calendar", default="1.0", help="calendar version with the AEZ rule")
    p.add_argument(
        "--reference",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "qa" / "reference_locations.csv",
    )

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # one line per request otherwise

    if args.command == "ingest-chirps":
        chirps.ingest(args.years, args.out, NIGERIA, workers=args.workers)
    elif args.command == "build-aez":
        aez.run(args.chirps, args.out, load_calendars(args.calendar), args.reference)


if __name__ == "__main__":
    main()
