"""CHIRPS v2.0 daily rainfall: download, clip to a region, store one NetCDF per year.

Source: UCSB Climate Hazards Center, Africa daily GeoTIFFs at 0.05 degrees
(https://data.chc.ucsb.edu/products/CHIRPS-2.0/africa_daily/tifs/p05/).
Each day is about 2.8 MB compressed; only the clipped region is kept, so a
Nigeria year is a few tens of MB on disk.

A year is written atomically (temp file, then rename), so an interrupted run
restarts at the first missing year.
"""

from __future__ import annotations

import gzip
import logging
import math
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import httpx
import numpy as np
import numpy.typing as npt
import xarray as xr
from rasterio.io import MemoryFile
from rasterio.windows import Window

from terratrix_pipeline.regions import BBox

log = logging.getLogger(__name__)

BASE_URL = "https://data.chc.ucsb.edu/products/CHIRPS-2.0/africa_daily/tifs/p05"
SOURCE = "CHIRPS v2.0 daily, Africa, 0.05 degrees (UCSB CHC)"

Fetcher = Callable[[date], bytes]


def day_url(day: date) -> str:
    return f"{BASE_URL}/{day.year}/chirps-v2.0.{day:%Y.%m.%d}.tif.gz"


def http_fetcher(client: httpx.Client, *, retries: int = 5) -> Fetcher:
    """Fetch one day's GeoTIFF, retrying network errors and 5xx/429 with backoff.

    Files are normally .tif.gz, but some months are stored uncompressed (e.g. December
    2021 is .tif only), so a 404 on .tif.gz falls back to .tif.
    """

    def get(url: str) -> bytes | None:
        for attempt in range(retries):
            try:
                resp = client.get(url)
                if resp.status_code == 200:
                    return resp.content
                if resp.status_code == 404:
                    return None
                if resp.status_code not in (429, 500, 502, 503, 504):
                    resp.raise_for_status()
            except httpx.TransportError as exc:
                log.debug("fetch %s failed (%s), attempt %d", url, exc, attempt + 1)
            time.sleep(2**attempt)
        raise RuntimeError(f"giving up on {url} after {retries} attempts")

    def fetch(day: date) -> bytes:
        url = day_url(day)
        for candidate in (url, url.removesuffix(".gz")):
            content = get(candidate)
            if content is not None:
                return content
        raise FileNotFoundError(f"{url} (and .tif) not found")

    return fetch


@dataclass(frozen=True)
class ClippedDay:
    precip: npt.NDArray[np.float32]
    """Rainfall in mm, rows north to south, NaN where CHIRPS has no data (sea)."""
    lat: npt.NDArray[np.float64]
    """Pixel-centre latitudes, descending."""
    lon: npt.NDArray[np.float64]
    """Pixel-centre longitudes, ascending."""


GZIP_MAGIC = b"\x1f\x8b"


def clip(tif: bytes, bbox: BBox) -> ClippedDay:
    """Read the pixels whose cells overlap `bbox` from a CHIRPS GeoTIFF (gzipped or not)."""
    raw = gzip.decompress(tif) if tif.startswith(GZIP_MAGIC) else tif
    with MemoryFile(raw) as mem, mem.open() as ds:
        inverse = ~ds.transform
        col0, row0 = inverse @ (bbox.west, bbox.north)
        col1, row1 = inverse @ (bbox.east, bbox.south)
        # Small tolerance: 2.4 / 0.05 is 47.99999... in floating point.
        c0, r0 = max(0, math.floor(col0 + 1e-6)), max(0, math.floor(row0 + 1e-6))
        c1, r1 = min(ds.width, math.ceil(col1 - 1e-6)), min(ds.height, math.ceil(row1 - 1e-6))
        if c1 <= c0 or r1 <= r0:
            raise ValueError("bbox does not overlap the CHIRPS grid")

        values = ds.read(1, window=Window(c0, r0, c1 - c0, r1 - r0)).astype(np.float32)
        nodata = ds.nodata if ds.nodata is not None else -9999.0
        values[(values == nodata) | (values < 0)] = np.nan

        t = ds.transform
        lon = t.c + (np.arange(c0, c1) + 0.5) * t.a
        lat = t.f + (np.arange(r0, r1) + 0.5) * t.e
    return ClippedDay(precip=values, lat=lat, lon=lon)


def year_path(out_dir: Path, year: int) -> Path:
    return out_dir / f"chirps_v2.0_{year}.nc"


def days_in(year: int) -> list[date]:
    first = date(year, 1, 1)
    return [first + timedelta(days=i) for i in range((date(year + 1, 1, 1) - first).days)]


def ingest_year(year: int, out_dir: Path, bbox: BBox, fetch: Fetcher, *, workers: int = 8) -> Path:
    """Download, clip and store one year. Skips the year if its file already exists."""
    path = year_path(out_dir, year)
    if path.exists():
        log.info("%d: already present, skipping", year)
        return path

    started = time.monotonic()
    days = days_in(year)
    log.info("%d: downloading %d days", year, len(days))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        clipped = list(pool.map(lambda d: clip(fetch(d), bbox), days))

    first = clipped[0]
    for d, c in zip(days, clipped, strict=True):
        if c.precip.shape != first.precip.shape or not (
            np.allclose(c.lat, first.lat) and np.allclose(c.lon, first.lon)
        ):
            raise ValueError(f"{d}: grid differs from {days[0]}")

    ds = xr.Dataset(
        {"precip": (("time", "lat", "lon"), np.stack([c.precip for c in clipped]))},
        coords={"time": np.array(days, dtype="datetime64[D]"), "lat": first.lat, "lon": first.lon},
        attrs={
            "source": SOURCE,
            "source_url": BASE_URL,
            "bbox": f"{bbox.west},{bbox.south},{bbox.east},{bbox.north}",
        },
    )
    ds["precip"].attrs.update(units="mm/day", long_name="daily precipitation")

    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".nc.part")
    ds.to_netcdf(
        tmp,
        engine="h5netcdf",
        encoding={"precip": {"compression": "gzip", "compression_opts": 4}},
    )
    tmp.rename(path)
    log.info(
        "%d: %d days, grid %dx%d, %.0f s",
        year,
        len(days),
        first.precip.shape[0],
        first.precip.shape[1],
        time.monotonic() - started,
    )
    return path


def ingest(
    years: range, out_dir: Path, bbox: BBox, *, workers: int = 8, timeout: float = 60.0
) -> list[Path]:
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        fetch = http_fetcher(client)
        return [ingest_year(y, out_dir, bbox, fetch, workers=workers) for y in years]
