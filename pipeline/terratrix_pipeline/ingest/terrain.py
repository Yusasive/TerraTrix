"""Inputs for the 30 m flood layers (ARCHITECTURE §8.6).

- Copernicus DEM GLO-30: 1-degree COG tiles from the AWS open data bucket.
  Attribution: "© DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018
  provided under COPERNICUS by the European Union and ESA; all rights reserved."
  Ocean tiles do not exist (404) and are skipped.
- JRC Global Surface Water v1.4 (2021) occurrence: 10-degree tiles (Pekel et al. 2016).
"""

from __future__ import annotations

import logging
import math
import time
from pathlib import Path

import httpx

from terratrix_pipeline.regions import BBox

log = logging.getLogger(__name__)

DEM_URL = "https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif"
GSW_URL = "https://storage.googleapis.com/global-surface-water/downloads2021/occurrence/{name}.tif"
DEM_SOURCE = "Copernicus DEM GLO-30 (AWS open data)"
GSW_SOURCE = "JRC Global Surface Water occurrence v1.4 2021"


def dem_tile_name(lat: int, lon: int) -> str:
    ns, ew = ("N" if lat >= 0 else "S"), ("E" if lon >= 0 else "W")
    return f"Copernicus_DSM_COG_10_{ns}{abs(lat):02d}_00_{ew}{abs(lon):03d}_00_DEM"


def dem_tiles(bbox: BBox) -> list[tuple[int, int]]:
    """(lat, lon) of the south-west corner of every 1-degree tile overlapping `bbox`."""
    return [
        (lat, lon)
        for lat in range(math.floor(bbox.south), math.ceil(bbox.north))
        for lon in range(math.floor(bbox.west), math.ceil(bbox.east))
    ]


def gsw_tile_name(lat: float, lon: float) -> str:
    """GSW tiles are named by their west and north edges, e.g. 0E_10N covers 0-10E, 0-10N."""
    west = math.floor(lon / 10) * 10
    north = math.floor(lat / 10) * 10 + 10
    return f"occurrence_{abs(west)}{'E' if west >= 0 else 'W'}_{abs(north)}{'N' if north >= 0 else 'S'}v1_4_2021"


def gsw_tiles(bbox: BBox) -> list[str]:
    names = {
        gsw_tile_name(lat + 0.5, lon + 0.5)
        for lat in range(math.floor(bbox.south), math.ceil(bbox.north))
        for lon in range(math.floor(bbox.west), math.ceil(bbox.east))
    }
    return sorted(names)


RETRIES = 5


def _fetch(client: httpx.Client, url: str, path: Path) -> Path | None:
    with client.stream("GET", url) as resp:
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        tmp = path.with_suffix(".part")
        with tmp.open("wb") as fh:
            for chunk in resp.iter_bytes(1 << 20):
                fh.write(chunk)
    tmp.rename(path)
    return path


def _download(client: httpx.Client, url: str, path: Path) -> Path | None:
    """Fetch `url` to `path` (kept if present). Network errors and 5xx are retried with backoff."""
    if path.exists():
        return path
    for attempt in range(1, RETRIES + 1):
        try:
            return _fetch(client, url, path)
        except (httpx.TransportError, httpx.HTTPStatusError) as exc:
            retryable = (
                not isinstance(exc, httpx.HTTPStatusError) or exc.response.status_code >= 500
            )
            if not retryable or attempt == RETRIES:
                raise
            log.warning("%s: %s; retry %d/%d", path.name, exc, attempt, RETRIES - 1)
            time.sleep(2**attempt)
    raise AssertionError("unreachable")


def download(bbox: BBox, out_dir: Path, *, timeout: float = 300.0) -> tuple[list[Path], list[Path]]:
    """DEM and GSW tiles covering `bbox` (cached). Returns (dem paths, gsw paths)."""
    (out_dir / "dem").mkdir(parents=True, exist_ok=True)
    (out_dir / "gsw").mkdir(parents=True, exist_ok=True)
    dem, gsw = [], []
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        for lat, lon in dem_tiles(bbox):
            name = dem_tile_name(lat, lon)
            path = _download(client, DEM_URL.format(name=name), out_dir / "dem" / f"{name}.tif")
            if path is None:
                log.info("DEM %s: no tile (ocean)", name)
            else:
                dem.append(path)
        for name in gsw_tiles(bbox):
            path = _download(client, GSW_URL.format(name=name), out_dir / "gsw" / f"{name}.tif")
            if path is not None:
                gsw.append(path)
    log.info("terrain inputs: %d DEM tiles, %d GSW tiles", len(dem), len(gsw))
    return dem, gsw
