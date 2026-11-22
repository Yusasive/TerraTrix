"""Command line: `tt-pipeline <stage> ...` (ARCHITECTURE §8.2 local runs)."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
from pathlib import Path

from terratrix_pipeline import publish
from terratrix_pipeline.compute import (
    agreement,
    cropland,
    flood,
    flood_cells,
    flood_stack,
    heat,
    rainfall,
)
from terratrix_pipeline.ingest import boundaries, chirps, era5land, era5precip, terrain, worldcover
from terratrix_pipeline.prepare import aez
from terratrix_pipeline.prepare import cells as cells_stage
from terratrix_pipeline.regions import NIGERIA, BBox
from terratrix_scoring import Crop, PlantingBucket, load_calendars


def _years(value: str) -> range:
    first, _, last = value.partition("-")
    return range(int(first), int(last or first) + 1)


def run_publish(args: argparse.Namespace) -> None:
    from collections.abc import Iterator

    import pandas as pd
    import xarray as xr

    from terratrix_scoring import Crop, PlantingBucket, load_config

    log = logging.getLogger(__name__)
    cfg = load_config(args.model)
    cells = pd.read_csv(args.cells)
    bounds = boundaries.load(args.boundaries)
    population = None
    if args.cropland is not None:
        crop = pd.read_csv(args.cropland)
        cells = cells.merge(crop, on="cell_id", how="left", validate="one_to_one")
        if cells["cropland_fraction"].isna().any():
            raise SystemExit("the cropland file does not cover every cell: re-run compute-cropland")
        population = (cells["cropland_fraction"] >= cropland.MIN_CROPLAND_FRACTION).to_numpy()
    cell_ids = set(cells["cell_id"])

    if args.rainfall is not None:  # one crop and bucket, spelled out
        inputs = [publish.Inputs(args.rainfall, args.heat, args.agreement)]
    else:
        inputs = publish.discover_inputs(args.indicators)
    if not inputs:
        raise SystemExit(f"no *_rainfall.nc files in {args.indicators}")

    flood = None
    if args.flood_stack is not None:  # sampled once, shared by every crop and bucket
        flood = flood_cells.cell_flood(args.flood_stack, cells["cell_id"].tolist())

    # Which crop, bucket and window each input is, and what the active version held for it.
    # Looked up now: the combos below run inside publish.load's event loop.
    keys: dict[Path, tuple[Crop, PlantingBucket, int]] = {}
    for spec in inputs:
        with xr.open_dataset(spec.rainfall, engine="h5netcdf") as rain:
            keys[spec.rainfall] = (
                Crop(rain.attrs["crop"]),
                PlantingBucket(rain.attrs["bucket"]),
                int(rain.sizes.get("year", 30)),
            )
    previous_all = asyncio.run(publish.previous_quantiles_for(args.dsn, set(keys.values())))

    summary: list[dict[str, object]] = []

    def combos() -> Iterator[publish.Combo]:
        for spec in inputs:
            heat = xr.load_dataset(spec.heat, engine="h5netcdf") if spec.heat else None
            agree = xr.load_dataset(spec.agreement, engine="h5netcdf") if spec.agreement else None
            with xr.open_dataset(spec.rainfall, engine="h5netcdf") as rain:
                crop, bucket = Crop(rain.attrs["crop"]), PlantingBucket(rain.attrs["bucket"])
                window = int(rain.sizes.get("year", 30))
                prepared = publish.prepare(
                    cells,
                    rain,
                    cfg,
                    data_version=args.data_version,
                    crop=crop,
                    bucket=bucket,
                    window=window,
                    flood=flood,
                    heat=heat,
                    agreement=agree,
                    population=population,
                )
            previous = previous_all[(crop, bucket, window)]
            publish.check(
                prepared,
                cell_ids,
                previous_quantiles=previous,
                method_change=args.method_change,
                crop=crop,
                bucket=bucket,
                window=window,
            )
            if (crop, bucket, window) == (Crop.MAIZE, PlantingBucket.MAIN, 30):
                prepared.qa["reference"] = publish.reference_check(
                    prepared, cells, args.reference, cfg
                )
            summary.append(
                {
                    "combo": f"{crop.value}/{bucket.value}/{window}",
                    "hazards": ["drought"]
                    + (["flood"] if flood is not None else [])
                    + (["heat"] if heat is not None else []),
                    "source_agreement": agree is not None,
                    "years": rain.attrs.get("years"),
                }
            )
            log.info("prepared %s", summary[-1]["combo"])
            yield publish.Combo(crop, bucket, window, prepared)

    lineage = {
        **(
            {"flood": {"stack": args.flood_stack.name, "indicators_missing": ["INUND_FREQ"]}}
            if flood is not None
            else {}
        ),
        "aez": "rainfall LGP v1.0 (provisional, methodology R15)",
        "boundaries": {"source": boundaries.SOURCE, "sha256": bounds.checksums},
        "normalization_population": (
            f"cells with cropland_fraction >= {cropland.MIN_CROPLAND_FRACTION} "
            f"({int(population.sum())} of {len(cells)})"
            if population is not None
            else "all land cells (no cropland file given)"
        ),
    }
    asyncio.run(
        publish.load(
            args.dsn,
            data_version=args.data_version,
            cfg=cfg,
            calendar_version=args.calendar,
            cells=cells,
            boundaries=bounds,
            combos=combos(),
            lineage=lineage,
            activate=not args.no_activate,
        )
    )
    log.info("published %s: %s", args.data_version, json.dumps(summary)[:600])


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

    p = sub.add_parser("ingest-terrain", help="Download Copernicus DEM GLO-30 and JRC GSW tiles")
    p.add_argument("--out", type=Path, default=Path("data/raw/terrain"))
    p.add_argument(
        "--bbox", type=float, nargs=4, metavar=("W", "S", "E", "N"), help="default: Nigeria"
    )

    p = sub.add_parser(
        "compute-flood", help="Flood stack tiles: ELEV, HAND, DIST_RIVER, GSW_OCC_500M"
    )
    p.add_argument("--terrain", type=Path, default=Path("data/raw/terrain"))
    p.add_argument("--out", type=Path, default=Path("data/derived/flood"))
    p.add_argument(
        "--bbox", type=float, nargs=4, metavar=("W", "S", "E", "N"), help="default: Nigeria"
    )
    p.add_argument("--buffer", type=float, default=0.1, help="degrees around each 1-degree block")

    p = sub.add_parser("build-flood-stack", help="Mosaic the flood tiles into one multi-band COG")
    p.add_argument("--tiles", type=Path, default=Path("data/derived/flood"))
    p.add_argument("--out", type=Path, default=Path("data/derived/cog/flood_stack_30m.tif"))

    p = sub.add_parser(
        "ingest-era5-precip",
        help="Download ERA5 daily total precipitation (CDS), the source-agreement check",
    )
    p.add_argument("--years", type=_years, required=True, help="e.g. 1996-2025")
    p.add_argument("--out", type=Path, default=Path("data/raw/era5_precip"))

    p = sub.add_parser(
        "compute-agreement", help="CHIRPS vs ERA5 seasonal rainfall correlation per pixel"
    )
    p.add_argument("--crop", type=Crop, default=Crop.MAIZE)
    p.add_argument("--bucket", type=PlantingBucket, default=PlantingBucket.MAIN)
    p.add_argument("--years", type=_years, required=True, help="same window as compute-rainfall")
    p.add_argument("--chirps", type=Path, default=Path("data/raw/chirps"))
    p.add_argument("--era5", type=Path, default=Path("data/raw/era5_precip"))
    p.add_argument(
        "--rainfall",
        type=Path,
        required=True,
        help="compute-rainfall output: its onsets place the seasons",
    )
    p.add_argument("--aez", type=Path, default=Path("data/derived/aez/aez_v1.0.nc"))
    p.add_argument("--out", type=Path, default=Path("data/derived/indicators"))
    p.add_argument("--calendar", default="1.0")

    p = sub.add_parser("ingest-worldcover", help="Download ESA WorldCover 10 m tiles for Nigeria")
    p.add_argument("--out", type=Path, default=Path("data/raw/worldcover"))

    p = sub.add_parser(
        "compute-cropland", help="Cropland fraction of every H3 cell from WorldCover (M1-A2)"
    )
    p.add_argument("--worldcover", type=Path, default=Path("data/raw/worldcover"))
    p.add_argument("--cells", type=Path, default=Path("data/derived/cells/cells_res7.csv.gz"))
    p.add_argument("--out", type=Path, default=Path("data/derived/cells/cropland_res7.csv.gz"))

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

    p = sub.add_parser("build-cells", help="H3 res-7 cell index with state, LGA, AEZ and pixels")
    p.add_argument("--boundaries", type=Path, default=Path("data/raw/boundaries"))
    p.add_argument("--aez", type=Path, default=Path("data/derived/aez/aez_v1.0.nc"))
    p.add_argument("--era5", type=Path, default=Path("data/raw/era5land_tmax"))
    p.add_argument("--out", type=Path, default=Path("data/derived/cells/cells_res7.csv.gz"))

    p = sub.add_parser("publish", help="Normalize, fan out and publish a data version to Postgres")
    p.add_argument("--data-version", required=True, help="e.g. 2026.10-dev1 (immutable)")
    p.add_argument(
        "--indicators",
        type=Path,
        default=Path("data/derived/indicators"),
        help="publish every crop and bucket found here: <crop>_<bucket>_<n>y_rainfall.nc with "
        "its _heat.nc and _agreement.nc",
    )
    p.add_argument(
        "--rainfall",
        type=Path,
        default=None,
        help="publish only this crop and bucket (compute-rainfall output); then pass "
        "--heat and --agreement for it",
    )
    p.add_argument("--cells", type=Path, default=Path("data/derived/cells/cells_res7.csv.gz"))
    p.add_argument("--boundaries", type=Path, default=Path("data/raw/boundaries"))
    p.add_argument(
        "--flood-stack",
        type=Path,
        default=None,
        help="flood stack COG (build-flood-stack); adds cell flood scores to the version",
    )
    p.add_argument(
        "--heat",
        type=Path,
        default=None,
        help="compute-heat output (.nc); adds heat scores to the version",
    )
    p.add_argument(
        "--agreement",
        type=Path,
        default=None,
        help="compute-agreement output (.nc); stores CHIRPS-ERA5 agreement for confidence",
    )
    p.add_argument(
        "--cropland",
        type=Path,
        default=None,
        help="compute-cropland output: only cells with at least 5%% cropland set the percentile "
        "scale (all cells are still scored)",
    )
    p.add_argument("--model", default="1.0")
    p.add_argument("--calendar", default="1.0")
    p.add_argument("--dsn", default=os.environ.get("TT_PUBLISH_DSN", publish.dsn_default()))
    p.add_argument(
        "--method-change",
        action="store_true",
        help="declare a method change: skips the drift gate against the previous version",
    )
    p.add_argument(
        "--no-activate", action="store_true", help="load without switching the API to it"
    )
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
    elif args.command == "ingest-era5-precip":
        era5precip.ingest(args.years, args.out, NIGERIA)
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
    elif args.command == "build-cells":
        cells_stage.run(boundaries.load(args.boundaries), args.aez, args.era5, args.out)
    elif args.command == "publish":
        run_publish(args)
    elif args.command == "ingest-terrain":
        terrain.download(BBox(*args.bbox) if args.bbox else NIGERIA, args.out)
    elif args.command == "compute-flood":
        area = BBox(*args.bbox) if args.bbox else NIGERIA
        flood.run(
            sorted((args.terrain / "dem").glob("*.tif")),
            sorted((args.terrain / "gsw").glob("*.tif")),
            args.out,
            area,
            args.buffer,
        )
    elif args.command == "compute-agreement":
        agreement.run(
            args.chirps,
            args.era5,
            args.rainfall,
            args.aez,
            args.out,
            load_calendars(args.calendar),
            args.crop,
            args.bucket,
            args.years,
        )
    elif args.command == "ingest-worldcover":
        worldcover.download(NIGERIA, args.out)
    elif args.command == "compute-cropland":
        import pandas as pd

        ids = pd.read_csv(args.cells)["cell_id"].tolist()
        frame = cropland.cropland_fractions(sorted(args.worldcover.glob("*_Map.tif")), ids)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        frame.to_csv(args.out, index=False)
        share = float((frame["cropland_fraction"] >= cropland.MIN_CROPLAND_FRACTION).mean())
        logging.getLogger(__name__).info(
            "cropland: %d cells, %.1f%% with at least %.0f%% cropland -> %s",
            len(frame),
            100 * share,
            100 * cropland.MIN_CROPLAND_FRACTION,
            args.out,
        )
    elif args.command == "build-flood-stack":
        flood_stack.assemble(sorted(args.tiles.glob("flood_*.tif")), args.out)
    elif args.command == "build-aez":
        aez.run(args.chirps, args.out, load_calendars(args.calendar), args.reference)


if __name__ == "__main__":
    main()
