"""Command line: `tt-pipeline <stage> ...` (ARCHITECTURE §8.2 local runs)."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from terratrix_pipeline.compute import heat, rainfall
from terratrix_pipeline.ingest import chirps, era5land
from terratrix_pipeline.prepare import aez
from terratrix_pipeline.regions import NIGERIA
from terratrix_scoring import Crop, PlantingBucket, load_calendars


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

    p = sub.add_parser("ingest-era5land", help="Download ERA5-Land daily max temperature (CDS)")
    p.add_argument("--years", type=_years, required=True, help="e.g. 1996-2025")
    p.add_argument("--out", type=Path, default=Path("data/raw/era5land_tmax"))
    p.add_argument(
        "--parallel", type=int, default=1, help="CDS requests in flight (the CDS asks for 1)"
    )

    p = sub.add_parser("build-aez", help="Agro-ecological zone map from CHIRPS rainfall")
    p.add_argument("--chirps", type=Path, default=Path("data/raw/chirps"))
    p.add_argument("--out", type=Path, default=Path("data/derived/aez"))
    p.add_argument("--calendar", default="1.0", help="calendar version with the AEZ rule")
    p.add_argument(
        "--reference",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "qa" / "reference_locations.csv",
    )

    p = sub.add_parser("compute-rainfall", help="Rainfall indicators for every pixel, one crop")
    p.add_argument("--crop", type=Crop, default=Crop.MAIZE)
    p.add_argument("--bucket", type=PlantingBucket, default=PlantingBucket.MAIN)
    p.add_argument("--years", type=_years, required=True, help="historical window, e.g. 1996-2025")
    p.add_argument("--chirps", type=Path, default=Path("data/raw/chirps"))
    p.add_argument("--aez", type=Path, default=Path("data/derived/aez/aez_v1.0.nc"))
    p.add_argument("--out", type=Path, default=Path("data/derived/indicators"))
    p.add_argument("--calendar", default="1.0")
    p.add_argument(
        "--reference",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "qa" / "reference_locations.csv",
    )

    p = sub.add_parser("compute-heat", help="Heat indicators for every ERA5-Land pixel, one crop")
    p.add_argument("--crop", type=Crop, default=Crop.MAIZE)
    p.add_argument("--bucket", type=PlantingBucket, default=PlantingBucket.MAIN)
    p.add_argument("--years", type=_years, required=True, help="historical window, e.g. 1996-2025")
    p.add_argument("--era5", type=Path, default=Path("data/raw/era5land_tmax"))
    p.add_argument("--aez", type=Path, default=Path("data/derived/aez/aez_v1.0.nc"))
    p.add_argument(
        "--rainfall",
        type=Path,
        default=None,
        help="rainfall stage output with per-year onsets (default: nominal dates)",
    )
    p.add_argument("--out", type=Path, default=Path("data/derived/indicators"))
    p.add_argument("--calendar", default="1.0")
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
    elif args.command == "ingest-era5land":
        era5land.ingest(args.years, args.out, NIGERIA, parallel=args.parallel)
    elif args.command == "compute-rainfall":
        rainfall.run(
            args.chirps,
            args.aez,
            args.out,
            load_calendars(args.calendar),
            args.crop,
            args.bucket,
            args.years,
            args.reference,
        )
    elif args.command == "compute-heat":
        heat.run(
            args.era5,
            args.aez,
            args.rainfall,
            args.out,
            load_calendars(args.calendar),
            args.crop,
            args.bucket,
            args.years,
            args.reference,
        )
    elif args.command == "build-aez":
        aez.run(args.chirps, args.out, load_calendars(args.calendar), args.reference)


if __name__ == "__main__":
    main()
