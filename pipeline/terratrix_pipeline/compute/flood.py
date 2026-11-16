"""Flood terrain layers on the GLO-30 grid: ELEV, HAND, DIST_RIVER, GSW_OCC_500M (ARCHITECTURE §8.6).

The country is processed in 1-degree blocks, each with a buffer so flow paths do not
break at the block edge. Every block is written as a 6-band tile of the flood stack
(ADR-005) aligned to the GLO-30 grid; INUND_FREQ and S1_COVERAGE stay empty until the
Sentinel-1 run (C14).

Limitation: a river that enters a block from further away than the buffer has too small
an upstream area inside the block, so its drainage cells can fall below the stream
threshold. The blocks used for the Niger and Benue need a larger buffer or basin tiles
(HydroBASINS) before the stack is called final; see `--buffer`.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path

import numpy as np
import numpy.typing as npt
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.warp import reproject
from scipy import ndimage

from terratrix_pipeline import hydro
from terratrix_pipeline.regions import BBox
from terratrix_scoring.flood import BAND_NAMES, ELEV_OFFSET, NODATA

log = logging.getLogger(__name__)

STREAM_AREA_KM2 = 1.0  # contributing area that starts a channel
RIVER_ORDER = 4  # Strahler order of the rivers DIST_RIVER is measured to
PIXEL_DEG = 1 / 3600
BLOCK_DEG = 1
INUND_UNSET = NODATA  # no Sentinel-1 run yet
FOCAL_PIXELS = 17  # 17 x 30 m = 510 m window


def _open_all(paths: list[Path]) -> list[rasterio.DatasetReader]:
    return [rasterio.open(p) for p in paths]


def _read_window(
    sources: list[rasterio.DatasetReader],
    west: float,
    north: float,
    rows: int,
    cols: int,
    *,
    fill: float,
    resampling: Resampling,
) -> npt.NDArray[np.float64]:
    """Mosaic of `sources` on the 1-arc-second grid with north-west corner (west, north)."""
    dst = np.full((rows, cols), fill, dtype=np.float64)
    transform = from_origin(west, north, PIXEL_DEG, PIXEL_DEG)
    for src in sources:
        left, bottom, right, top = src.bounds
        if right <= west or left >= west + cols * PIXEL_DEG:
            continue
        if top <= north - rows * PIXEL_DEG or bottom >= north:
            continue
        part = np.full((rows, cols), np.nan, dtype=np.float64)
        reproject(
            rasterio.band(src, 1),
            part,
            dst_transform=transform,
            dst_crs="EPSG:4326",
            resampling=resampling,
            src_nodata=src.nodata,
            dst_nodata=np.nan,
        )
        np.copyto(dst, part, where=np.isfinite(part))
    return dst


def block_layers(
    dem: npt.NDArray[np.float64],
    gsw: npt.NDArray[np.float64],
    lat: npt.NDArray[np.float64],
) -> dict[str, npt.NDArray[np.float64]]:
    """HAND (m), DIST_RIVER (m) and GSW_OCC_500M (0..100) for one block, NaN where undefined."""
    dy, dx = hydro.pixel_size_m(lat, PIXEL_DEG, PIXEL_DEG)
    filled = hydro.fill_depressions(dem)
    fdir = hydro.flow_directions(filled, dy, dx)
    acc, order = hydro.accumulation(fdir)
    cell_km2 = dy * float(dx.mean()) / 1e6
    streams = acc * cell_km2 >= STREAM_AREA_KM2
    h = hydro.hand(filled, fdir, streams, order)
    rivers = hydro.strahler(fdir, streams, order) >= RIVER_ORDER
    if rivers.any():
        dist = ndimage.distance_transform_edt(~rivers, sampling=(dy, float(dx.mean())))
    else:
        dist = np.full(dem.shape, np.nan)
    occ = ndimage.maximum_filter(np.nan_to_num(gsw, nan=0.0), size=FOCAL_PIXELS, mode="nearest")
    land = np.isfinite(dem)
    return {
        "HAND": np.where(land, h, np.nan),
        "DIST_RIVER": np.where(land, dist, np.nan),
        "GSW_OCC_500M": np.where(land, occ, np.nan),
    }


def _pack(
    dem: npt.NDArray[np.float64], layers: dict[str, npt.NDArray[np.float64]]
) -> npt.NDArray[np.uint16]:
    """Quantize to the stack's scales (ADR-005): metres, decimetres, tens of metres, percent."""

    def q(
        x: npt.NDArray[np.float64], scale: float, offset: float, hi: float
    ) -> npt.NDArray[np.uint16]:
        v = np.clip(np.rint(x * scale + offset), 0, hi)
        return np.where(np.isfinite(x), v, NODATA).astype(np.uint16)

    rows, cols = dem.shape
    out = np.empty((6, rows, cols), dtype=np.uint16)
    out[0] = q(dem, 1, ELEV_OFFSET, 65534)
    out[1] = q(layers["HAND"], 10, 0, 65534)
    out[2] = q(layers["DIST_RIVER"], 0.1, 0, 65534)
    out[3] = q(layers["GSW_OCC_500M"], 1, 0, 100)
    out[4] = INUND_UNSET
    out[5] = 0  # S1_COVERAGE
    return out


def block_origin(lat: int, lon: int) -> tuple[float, float]:
    """(west, north) edge of the block on the GLO-30 grid.

    GLO-30 tiles are pixel-centred: pixel centres fall on whole degrees, so a tile named
    N06 E009 spans 8.99986 to 9.99986 degrees. Starting at 9.0 instead would sit half a
    pixel off the source, resample every read and leave a nodata column on each seam.
    """
    return lon - PIXEL_DEG / 2, lat + BLOCK_DEG + PIXEL_DEG / 2


def block_name(lat: int, lon: int) -> str:
    return f"flood_{'N' if lat >= 0 else 'S'}{abs(lat):02d}_{'E' if lon >= 0 else 'W'}{abs(lon):03d}.tif"


def blocks(bbox: BBox) -> list[tuple[int, int]]:
    return [
        (lat, lon)
        for lat in range(math.floor(bbox.south), math.ceil(bbox.north), BLOCK_DEG)
        for lon in range(math.floor(bbox.west), math.ceil(bbox.east), BLOCK_DEG)
    ]


def run_block(
    dem_src: list[rasterio.DatasetReader],
    gsw_src: list[rasterio.DatasetReader],
    lat: int,
    lon: int,
    out_dir: Path,
    buffer_deg: float,
) -> Path | None:
    core = round(BLOCK_DEG / PIXEL_DEG)
    pad = round(buffer_deg / PIXEL_DEG)
    rows = cols = core + 2 * pad
    tile_west, tile_north = block_origin(lat, lon)
    west, north = tile_west - pad * PIXEL_DEG, tile_north + pad * PIXEL_DEG
    dem = _read_window(dem_src, west, north, rows, cols, fill=np.nan, resampling=Resampling.nearest)
    core_dem = dem[pad : pad + core, pad : pad + core]
    if not np.isfinite(core_dem).any():
        return None  # sea
    gsw = _read_window(gsw_src, west, north, rows, cols, fill=0.0, resampling=Resampling.nearest)
    gsw[gsw >= 255] = 0.0  # 255 = no data
    lat_centres = np.asarray(north - (np.arange(rows) + 0.5) * PIXEL_DEG, dtype=np.float64)
    layers = block_layers(dem, gsw, lat_centres)
    packed = _pack(core_dem, {k: v[pad : pad + core, pad : pad + core] for k, v in layers.items()})
    path = out_dir / block_name(lat, lon)
    profile = {
        "driver": "GTiff",
        "width": core,
        "height": core,
        "count": 6,
        "dtype": "uint16",
        "nodata": NODATA,
        "crs": "EPSG:4326",
        "transform": from_origin(tile_west, tile_north, PIXEL_DEG, PIXEL_DEG),
        "tiled": True,
        "blockxsize": 512,
        "blockysize": 512,
        "compress": "zstd",
        "predictor": 2,
        "interleave": "pixel",
    }
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(packed)
        dst.descriptions = BAND_NAMES
    return path


def run(
    dem_paths: list[Path], gsw_paths: list[Path], out_dir: Path, bbox: BBox, buffer_deg: float = 0.1
) -> list[Path]:
    """Write one flood-stack tile per 1-degree block of `bbox` that has land. Existing tiles are kept."""
    out_dir.mkdir(parents=True, exist_ok=True)
    dem_src, gsw_src = _open_all(dem_paths), _open_all(gsw_paths)
    done = []
    try:
        for lat, lon in blocks(bbox):
            path = out_dir / block_name(lat, lon)
            if path.exists():
                done.append(path)
                continue
            result = run_block(dem_src, gsw_src, lat, lon, out_dir, buffer_deg)
            log.info("block %s: %s", block_name(lat, lon), "written" if result else "sea, skipped")
            if result:
                done.append(result)
    finally:
        for src in dem_src + gsw_src:
            src.close()
    return done
