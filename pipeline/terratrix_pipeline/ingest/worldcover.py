"""ESA WorldCover 10 m land cover, for the cropland fraction of every cell (ARCHITECTURE §8.7).

Version 2.0, 2021 map, 3-degree COG tiles from the ESA open bucket. Class 40 is cropland.
Licence CC-BY 4.0: "© ESA WorldCover project 2021 / Contains modified Copernicus Sentinel data
(2021) processed by ESA WorldCover consortium". Tiles that do not exist (open sea) are skipped.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path

import httpx

from terratrix_pipeline.ingest.terrain import _download
from terratrix_pipeline.regions import BBox

log = logging.getLogger(__name__)

TILE_DEGREES = 3
URL = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/{name}"
SOURCE = "ESA WorldCover 10 m 2021 v200"


def tile_name(lat: int, lon: int) -> str:
    """Tiles are named by their south-west corner, in multiples of 3 degrees."""
    ns, ew = ("N" if lat >= 0 else "S"), ("E" if lon >= 0 else "W")
    return f"ESA_WorldCover_10m_2021_v200_{ns}{abs(lat):02d}{ew}{abs(lon):03d}_Map.tif"


def tiles(bbox: BBox) -> list[tuple[int, int]]:
    """South-west corner of every tile overlapping `bbox`."""
    step = TILE_DEGREES
    return [
        (lat, lon)
        for lat in range(math.floor(bbox.south / step) * step, math.ceil(bbox.north), step)
        for lon in range(math.floor(bbox.west / step) * step, math.ceil(bbox.east), step)
    ]


def download(bbox: BBox, out_dir: Path, *, timeout: float = 600.0) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    found = []
    with httpx.Client(timeout=timeout, follow_redirects=True) as client:
        for lat, lon in tiles(bbox):
            name = tile_name(lat, lon)
            path = _download(client, URL.format(name=name), out_dir / name)
            if path is None:
                log.info("WorldCover %s: no tile (open sea)", name)
            else:
                found.append(path)
    log.info("WorldCover: %d tiles", len(found))
    return found
