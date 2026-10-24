"""ERA5-Land daily maximum 2 m temperature from the Copernicus CDS (methodology §2).

Dataset: "ERA5-Land post-processed daily statistics" (derived-era5-land-daily-statistics),
daily maximum of hourly 2 m temperature with days in UTC+01:00 (Nigerian time).
Licence CC-BY 4.0; attribution in pipeline/README.md. Needs a CDS API key in ~/.cdsapirc.

One request per year. Requests wait in the CDS queue (minutes to hours), so a few
run in parallel. Each year is normalized (°C, time/lat/lon names) and written
atomically; an interrupted run restarts at the first missing year.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import xarray as xr

from terratrix_pipeline.regions import BBox

log = logging.getLogger(__name__)

DATASET = "derived-era5-land-daily-statistics"
SOURCE = "ERA5-Land post-processed daily statistics, 2m temperature daily maximum, UTC+01:00"
ATTRIBUTION = "Contains modified Copernicus Climate Change Service information (CC-BY 4.0)"

# (request, target path) -> None. The real one wraps cdsapi.Client.retrieve.
Retriever = Callable[[dict[str, Any], Path], None]


def request_for(year: int, bbox: BBox) -> dict[str, Any]:
    return {
        "variable": ["2m_temperature"],
        "year": str(year),
        "month": [f"{m:02d}" for m in range(1, 13)],
        "day": [f"{d:02d}" for d in range(1, 32)],
        "daily_statistic": "daily_maximum",
        "time_zone": "utc+01:00",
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
    return out_dir / f"era5land_tmax_{year}.nc"


def normalize(raw: xr.Dataset, year: int) -> xr.Dataset:
    """CDS output -> tmax (°C) on (time, lat, lon), latitudes descending."""
    names = {"valid_time": "time", "latitude": "lat", "longitude": "lon"}
    ds = raw.rename({k: v for k, v in names.items() if k in raw.dims or k in raw.coords})
    t2m = ds["t2m"]
    if t2m.attrs.get("units") != "K":
        raise ValueError(f"expected t2m in K, got {t2m.attrs.get('units')!r}")
    tmax = (t2m - 273.15).astype(np.float32)
    tmax = tmax.drop_vars([c for c in tmax.coords if c not in ("time", "lat", "lon")])
    tmax = tmax.sortby("time").sortby("lat", ascending=False)
    tmax.attrs = {"units": "degC", "long_name": "daily maximum 2 m temperature"}

    days = (np.datetime64(f"{year + 1}-01-01") - np.datetime64(f"{year}-01-01")).astype(int)
    if tmax.sizes["time"] != days:
        raise ValueError(f"{year}: got {tmax.sizes['time']} days, expected {days}")
    if str(tmax.time.values[0])[:10] != f"{year}-01-01":
        raise ValueError(f"{year}: first day is {str(tmax.time.values[0])[:10]}")
    return xr.Dataset({"tmax": tmax}, attrs={"source": SOURCE, "attribution": ATTRIBUTION})


def ingest_year(year: int, out_dir: Path, bbox: BBox, retrieve: Retriever) -> Path:
    path = year_path(out_dir, year)
    if path.exists():
        log.info("%d: already present, skipping", year)
        return path
    out_dir.mkdir(parents=True, exist_ok=True)
    raw_path = out_dir / f".era5land_tmax_{year}.download.nc"
    started = time.monotonic()
    log.info("%d: requesting from CDS", year)
    _retrieve_with_queue_retry(retrieve, request_for(year, bbox), raw_path, year)
    with xr.open_dataset(raw_path) as raw:
        ds = normalize(raw, year).load()
    tmp = path.with_suffix(".nc.part")
    ds.to_netcdf(
        tmp, engine="h5netcdf", encoding={"tmax": {"compression": "gzip", "compression_opts": 4}}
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


# The CDS rejects jobs beyond a per-user queue limit for this dataset ("Please configure
# your scripts to request data sequentially"). Such rejections are retried after a wait.
QUEUE_LIMIT_MESSAGE = "Maximum number queued requests"
QUEUE_RETRY_WAIT_S = 600
QUEUE_RETRIES = 12


def _retrieve_with_queue_retry(
    retrieve: Retriever,
    request: dict[str, Any],
    target: Path,
    year: int,
    *,
    wait_s: float = QUEUE_RETRY_WAIT_S,
) -> None:
    for attempt in range(1, QUEUE_RETRIES + 1):
        try:
            retrieve(request, target)
            return
        except Exception as exc:
            if QUEUE_LIMIT_MESSAGE not in str(exc) or attempt == QUEUE_RETRIES:
                raise
            log.warning(
                "%d: CDS queue full, retrying in %.0f s (attempt %d)", year, wait_s, attempt
            )
            time.sleep(wait_s)


class IngestError(RuntimeError):
    def __init__(self, failed: dict[int, str]):
        self.failed = failed
        super().__init__("years failed: " + ", ".join(f"{y} ({msg})" for y, msg in failed.items()))


def ingest(
    years: range, out_dir: Path, bbox: BBox, *, parallel: int = 1, retrieve: Retriever | None = None
) -> list[Path]:
    """Ingest every year; a failed year is reported at the end instead of stopping the run.

    Keep `parallel` at 1 for the real CDS: it limits queued requests per user.
    """
    fetch = retrieve or cds_retriever()
    failed: dict[int, str] = {}

    def one(year: int) -> Path | None:
        try:
            return ingest_year(year, out_dir, bbox, fetch)
        except Exception as exc:
            log.error("%d: failed: %s", year, str(exc).splitlines()[-1] if str(exc) else exc)
            failed[year] = str(exc).splitlines()[-1] if str(exc) else type(exc).__name__
            return None

    with ThreadPoolExecutor(max_workers=parallel) as pool:
        paths = [p for p in pool.map(one, years) if p is not None]
    if failed:
        raise IngestError(failed)
    return paths
