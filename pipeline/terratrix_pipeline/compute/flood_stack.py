"""Assemble the block tiles into the single flood stack COG (ARCHITECTURE §8.6, ADR-005).

The tiles are mosaicked through a VRT, so nothing is held in memory, and written with
GDAL's COG driver: 512 x 512 tiles, pixel-interleaved so one block read returns all six
bands, ZSTD with a horizontal predictor, internal overviews.
"""

from __future__ import annotations

import logging
from pathlib import Path

import rasterio
from rasterio.shutil import copy as rio_copy

from terratrix_scoring.flood import BAND_NAMES, NODATA

log = logging.getLogger(__name__)


def build_vrt(tiles: list[Path], out_vrt: Path) -> Path:
    """A VRT mosaic of `tiles` (all on one grid, 6 uint16 bands each)."""
    if not tiles:
        raise ValueError("no tiles to mosaic")
    infos = []
    for path in tiles:
        with rasterio.open(path) as src:
            if src.count != len(BAND_NAMES) or src.dtypes[0] != "uint16":
                raise ValueError(f"{path.name}: expected {len(BAND_NAMES)} uint16 bands")
            infos.append((path, src.transform, src.width, src.height, src.block_shapes[0]))
    res_x, res_y = infos[0][1].a, -infos[0][1].e
    west = min(t.c for _, t, *_ in infos)
    north = max(t.f for _, t, *_ in infos)
    east = max(t.c + w * res_x for _, t, w, *_ in infos)
    south = min(t.f - h * res_y for _, t, _, h, _ in infos)
    width, height = round((east - west) / res_x), round((north - south) / res_y)
    for path, t, *_ in infos:  # every tile must sit on the mosaic grid
        if (
            abs((t.c - west) / res_x - round((t.c - west) / res_x)) > 1e-6
            or abs(t.a - res_x) > 1e-12
        ):
            raise ValueError(f"{path.name} is not on the same grid as the other tiles")

    bands = []
    for b, name in enumerate(BAND_NAMES, start=1):
        sources = "".join(
            f'<SimpleSource><SourceFilename relativeToVRT="0">{path.resolve()}</SourceFilename>'
            f"<SourceBand>{b}</SourceBand>"
            f'<SrcRect xOff="0" yOff="0" xSize="{w}" ySize="{h}"/>'
            f'<DstRect xOff="{round((t.c - west) / res_x)}" yOff="{round((north - t.f) / res_y)}" '
            f'xSize="{w}" ySize="{h}"/></SimpleSource>'
            for path, t, w, h, _ in infos
        )
        bands.append(
            f'<VRTRasterBand dataType="UInt16" band="{b}"><Description>{name}</Description>'
            f"<NoDataValue>{NODATA}</NoDataValue>{sources}</VRTRasterBand>"
        )
    crs = rasterio.open(tiles[0]).crs.to_wkt()
    xml = (
        f'<VRTDataset rasterXSize="{width}" rasterYSize="{height}">'
        f"<SRS>{crs.replace('&', '&amp;').replace('<', '&lt;')}</SRS>"
        f"<GeoTransform>{west}, {res_x}, 0, {north}, 0, {-res_y}</GeoTransform>"
        f"{''.join(bands)}</VRTDataset>"
    )
    out_vrt.write_text(xml, encoding="utf-8")
    return out_vrt


def assemble(tiles: list[Path], out: Path) -> Path:
    """Write the multi-band COG. Existing output is replaced."""
    out.parent.mkdir(parents=True, exist_ok=True)
    vrt = build_vrt(tiles, out.with_suffix(".vrt"))
    tmp = out.with_suffix(".part")
    rio_copy(
        vrt,
        tmp,
        driver="COG",
        blocksize=512,
        compress="ZSTD",
        predictor=2,
        interleave="PIXEL",
        overview_resampling="NEAREST",  # averaging would blend nodata and distances
        bigtiff="IF_SAFER",
        num_threads="ALL_CPUS",
    )
    tmp.replace(out)
    vrt.unlink()
    with rasterio.open(out) as src:
        log.info(
            "flood stack %s: %d x %d, %d bands, %d overviews",
            out.name,
            src.width,
            src.height,
            src.count,
            len(src.overviews(1)),
        )
    return out


__all__ = ["assemble", "build_vrt"]
