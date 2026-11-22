"""Cropland fraction of every H3 res-7 cell from ESA WorldCover (ARCHITECTURE §8.7).

Each cell is sampled at the centres of its 343 res-10 children (about 65 m apart); the fraction
is the share of those points that fall on class 40 (cropland). Points outside every tile
(open sea) count as not cropland, so the fraction is a share of the whole cell. The result
decides which cells set the national percentile scale: cells with at least 5% cropland.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path

import h3
import numpy as np
import numpy.typing as npt
import pandas as pd
import rasterio
from rasterio.windows import Window

log = logging.getLogger(__name__)

CHILD_RESOLUTION = 10  # 343 children per res-7 cell
CROPLAND_CLASS = 40
MIN_CROPLAND_FRACTION = 0.05
CHUNK_CELLS = 8_000  # bounds memory: about 2.7 million points at a time


def child_points(cell_ids: Sequence[str]) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.float64]]:
    """(owner index, lat, lon) of every sample point of the given cells."""
    owners: list[int] = []
    coords: list[tuple[float, float]] = []
    for i, cell in enumerate(cell_ids):
        kids = h3.cell_to_children(cell, CHILD_RESOLUTION)
        owners.extend([i] * len(kids))
        coords.extend(h3.cell_to_latlng(k) for k in kids)
    return np.asarray(owners, dtype=np.int64), np.asarray(coords, dtype=np.float64)


def read_classes(
    tile: Path, lat: npt.NDArray[np.float64], lon: npt.NDArray[np.float64]
) -> npt.NDArray[np.int16]:
    """Land cover class at each point that falls inside `tile`, -1 elsewhere. Reads each block once."""
    out = np.full(lat.size, -1, dtype=np.int16)
    with rasterio.open(tile) as src:
        left, bottom, right, top = src.bounds
        near = np.flatnonzero((lat >= bottom) & (lat < top) & (lon >= left) & (lon < right))
        if near.size == 0:
            return out
        cols, rows = (~src.transform) * (lon[near], lat[near])
        rows, cols = np.floor(rows).astype(np.int64), np.floor(cols).astype(np.int64)
        ok = (rows >= 0) & (rows < src.height) & (cols >= 0) & (cols < src.width)
        near, rows, cols = near[ok], rows[ok], cols[ok]
        bh, bw = src.block_shapes[0]
        per_row = (src.width + bw - 1) // bw
        key = (rows // bh) * per_row + cols // bw
        order = np.argsort(key, kind="stable")
        near, rows, cols, key = near[order], rows[order], cols[order], key[order]
        starts = (
            np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
            if key.size
            else np.array([], dtype=np.intp)
        )
        ends = np.r_[starts[1:], key.size]
        for s, e in zip(starts, ends, strict=True):
            k = int(key[s])
            r0, c0 = (k // per_row) * bh, (k % per_row) * bw
            window = Window(c0, r0, min(bw, src.width - c0), min(bh, src.height - r0))
            block = src.read(1, window=window)
            out[near[s:e]] = block[rows[s:e] - r0, cols[s:e] - c0]
    return out


def cropland_fractions(tiles: Sequence[Path], cell_ids: Sequence[str]) -> pd.DataFrame:
    """`cell_id`, `cropland_fraction` (0 to 1) for every cell."""
    fractions = np.zeros(len(cell_ids))
    for start in range(0, len(cell_ids), CHUNK_CELLS):
        chunk = list(cell_ids[start : start + CHUNK_CELLS])
        owners, coords = child_points(chunk)
        classes = np.full(owners.size, -1, dtype=np.int16)
        for tile in tiles:
            found = read_classes(tile, coords[:, 0], coords[:, 1])
            np.copyto(classes, found, where=found >= 0)
        crop = np.bincount(owners[classes == CROPLAND_CLASS], minlength=len(chunk))
        total = np.bincount(owners, minlength=len(chunk))
        fractions[start : start + len(chunk)] = crop / np.maximum(total, 1)
        log.info("cropland: %d of %d cells", min(start + CHUNK_CELLS, len(cell_ids)), len(cell_ids))
    return pd.DataFrame({"cell_id": list(cell_ids), "cropland_fraction": fractions.round(4)})
