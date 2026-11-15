"""ERA5 daily total precipitation from the Copernicus CDS, for the source-agreement check.

The confidence score compares seasonal rainfall from CHIRPS with an independent source
(methodology §10). ERA5-Land would be the natural second source, but its daily-statistics
product leaves out accumulated variables such as precipitation, so this uses ERA5 on
single levels (0.25 degrees, about 28 km): "ERA5 post-processed daily statistics on
single levels", daily sum, days in UTC to match CHIRPS. Licence CC-BY 4.0; same CDS key
and the same queue behaviour as the Tmax download, one request per year.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Any

import numpy as np
import xarray as xr

from terratrix_pipeline.ingest.era5land import (
    ATTRIBUTION,
    IngestError,
    Retriever,
    _retrieve_with_queue_retry,
)
from terratrix_pipeline.regions import BBox

log = logging.getLogger(__name__)

DATASET = "derived-era5-single-levels-daily-statistics"
SOURCE = "ERA5 post-processed daily statistics on single levels, total precipitation daily sum, UTC"


def request_for(year: int, bbox: BBox) -> dict[str, Any]:
    return {
        "product_type": "reanalysis",
        "variable": ["total_precipitation"],
        "year": str(year),
        "month": [f"{m:02d}" for m in range(1, 13)],
        "day": [f"{d:02d}" for d in range(1, 32)],
        "daily_statistic": "daily_sum",
        "time_zone": "utc+00:00",
        "frequency": "1_hourly",
        "area": [bbox.north, bbox.west, bbox.south, bbox.east],
    }


def cds_retriever() -> Retriever:
    import cdsapi  # imported lazily: only needed for real downloads

    client = cdsapi.Client(quiet=True, progress=False)

    def retrieve(request: dict[str, Any], target: Path) -> None:
        client.retrieve(DATASET, request).download(str(target))

    return retrieve


def year_path(out_dir: Path, year: int) -> Path:
    return out_dir / f"era5_precip_{year}.nc"


def normalize(raw: xr.Dataset, year: int) -> xr.Dataset:
    """CDS output -> precip (mm per day) on (time, lat, lon), latitudes descending."""
    names = {"valid_time": "time", "latitude": "lat", "longitude": "lon"}
    ds = raw.rename({k: v for k, v in names.items() if k in raw.dims or k in raw.coords})
    tp = ds["tp"]
    if tp.attrs.get("units") != "m":
        raise ValueError(f"expected tp in m, got {tp.attrs.get('units')!r}")
    precip = (tp * 1000.0).clip(min=0).astype(np.float32)  # tiny negative values are rounding
    precip = precip.drop_vars([c for c in precip.coords if c not in ("time", "lat", "lon")])
    precip = precip.sortby("time").sortby("lat", ascending=False)
    precip.attrs = {"units": "mm", "long_name": "daily total precipitation"}

    days = (np.datetime64(f"{year + 1}-01-01") - np.datetime64(f"{year}-01-01")).astype(int)
    if precip.sizes["time"] != days:
        raise ValueError(f"{year}: got {precip.sizes['time']} days, expected {days}")
    if str(precip.time.values[0])[:10] != f"{year}-01-01":
        raise ValueError(f"{year}: first day is {str(precip.time.values[0])[:10]}")
    return xr.Dataset({"precip": precip}, attrs={"source": SOURCE, "attribution": ATTRIBUTION})


def ingest_year(year: int, out_dir: Path, bbox: BBox, retrieve: Retriever) -> Path:
    path = year_path(out_dir, year)
    if path.exists():
        log.info("%d: already present, skipping", year)
        return path
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_path = out_dir / f".era5_precip_{year}.download.nc"
    started = time.monotonic()
    log.info("%d: requesting precipitation from CDS", year)
    _retrieve_with_queue_retry(retrieve, request_for(year, bbox), raw_path, year)
    with xr.open_dataset(raw_path) as raw:
        ds = normalize(raw, year).load()
    tmp = path.with_suffix(".nc.part")
    ds.to_netcdf(
        tmp, engine="h5netcdf", encoding={"precip": {"compression": "gzip", "compression_opts": 4}}
    )
    tmp.rename(path)
    raw_path.unlink()
    log.info(
        "%d: %d days, grid %dx%d, %.0f s",
        year,
        ds.sizes["time"],
        ds.sizes["lat"],
        ds.sizes["lon"],
        time.monotonic() - started,
    )
    return path


def ingest(
    years: range, out_dir: Path, bbox: BBox, *, retrieve: Retriever | None = None
) -> list[Path]:
    """Ingest every year, one request at a time; failed years are reported at the end."""
    fetch = retrieve or cds_retriever()
    failed: dict[int, str] = {}
    paths: list[Path] = []
    for year in years:
        try:
            paths.append(ingest_year(year, out_dir, bbox, fetch))
        except Exception as exc:
            message = str(exc).splitlines()[-1] if str(exc) else type(exc).__name__
            log.error("%d: failed: %s", year, message)
            failed[year] = message
    if failed:
        raise IngestError(failed)
    return paths
