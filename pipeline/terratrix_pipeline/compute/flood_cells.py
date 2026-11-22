"""Cell-level flood indicators from the flood stack (ARCHITECTURE §8.6 step 5, §8.7).

Each H3 res-7 cell is sampled at the centres of its 49 res-9 children (about 300 m
apart), in one pass over the COG ordered by block. That approximates the zonal mean of
the 30 m layers without touching the billion pixels a true zonal statistic would read.

The pooled samples also give the national quantile tables for HAND, DIST_RIVER and
GSW_OCC_500M, so the point scores the API computes from the 30 m stack use the same
distribution as the cell scores. Each cell contributes the same number of samples.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import h3
import numpy as np
import numpy.typing as npt
import pandas as pd
import rasterio
from rasterio.windows import Window

from terratrix_scoring.flood import BAND_NAMES, DIST_PER_UNIT_M, HAND_PER_UNIT_M, NODATA

log = logging.getLogger(__name__)

CHILD_RESOLUTION = 9  # 49 children per res-7 cell
FLOOD_INDICATORS = ("HAND", "DIST_RIVER", "GSW_OCC_500M")
_BAND = {name: BAND_NAMES.index(name) for name in BAND_NAMES}
_SCALE = {"HAND": HAND_PER_UNIT_M, "DIST_RIVER": DIST_PER_UNIT_M, "GSW_OCC_500M": 1.0}


@dataclass
class CellFlood:
    """Per-cell mean indicator values and the pooled 30 m samples behind them."""

    cells: pd.DataFrame  # cell_id, HAND, DIST_RIVER, GSW_OCC_500M (NaN = no valid sample), n_valid
    samples: dict[str, npt.NDArray[np.float64]]  # pooled valid samples per indicator
    # Index (into `cells`) of the cell each pooled sample belongs to, so a population can be chosen.
    sample_cells: dict[str, npt.NDArray[np.int64]]


def sample_points(cell_ids: list[str]) -> tuple[npt.NDArray[np.int64], npt.NDArray[np.float64]]:
    """(owner index, [lat, lon]) of every sample point."""
    owners: list[int] = []
    coords: list[tuple[float, float]] = []
    for i, cell in enumerate(cell_ids):
        kids = h3.cell_to_children(cell, CHILD_RESOLUTION)
        owners.extend([i] * len(kids))
        coords.extend(h3.cell_to_latlng(k) for k in kids)
    return np.asarray(owners, dtype=np.int64), np.asarray(coords, dtype=np.float64)


def read_stack(
    cog: Path, lat: npt.NDArray[np.float64], lon: npt.NDArray[np.float64]
) -> npt.NDArray[np.uint16]:
    """Stack values (n, 6) at each point; NODATA outside the raster. Reads each block once."""
    out = np.full((lat.size, len(BAND_NAMES)), NODATA, dtype=np.uint16)
    with rasterio.open(cog) as src:
        # Pixel (row, col) from the affine transform; points are pixel centres or interior.
        inv = ~src.transform
        cols, rows = inv * (lon, lat)
        rows, cols = np.floor(rows).astype(np.int64), np.floor(cols).astype(np.int64)
        inside = (rows >= 0) & (rows < src.height) & (cols >= 0) & (cols < src.width)
        bh, bw = src.block_shapes[0]
        key = (rows // bh) * ((src.width + bw - 1) // bw) + cols // bw
        order = np.flatnonzero(inside)
        order = order[np.argsort(key[order], kind="stable")]
        blocks_per_row = (src.width + bw - 1) // bw
        sorted_keys = key[order]
        starts: Any = (
            np.flatnonzero(np.r_[True, sorted_keys[1:] != sorted_keys[:-1]]) if order.size else []
        )
        ends = np.r_[starts[1:], order.size] if order.size else []
        for s, e in zip(starts, ends, strict=True):
            idx = order[s:e]
            k = int(sorted_keys[s])
            r0, c0 = (k // blocks_per_row) * bh, (k % blocks_per_row) * bw
            win = Window(c0, r0, min(bw, src.width - c0), min(bh, src.height - r0))
            data = src.read(window=win)
            out[idx] = data[:, rows[idx] - r0, cols[idx] - c0].T
    return out


def cell_flood(cog: Path, cell_ids: list[str]) -> CellFlood:
    owners, coords = sample_points(cell_ids)
    log.info("sampling %d points for %d cells", owners.size, len(cell_ids))
    raw = read_stack(cog, coords[:, 0], coords[:, 1])
    cells = pd.DataFrame({"cell_id": cell_ids})
    samples: dict[str, npt.NDArray[np.float64]] = {}
    sample_cells: dict[str, npt.NDArray[np.int64]] = {}
    n_valid = np.zeros(len(cell_ids), dtype=np.int64)
    for name in FLOOD_INDICATORS:
        col = raw[:, _BAND[name]]
        valid = col != NODATA
        values = col.astype(np.float64) * _SCALE[name]
        total = np.bincount(owners[valid], weights=values[valid], minlength=len(cell_ids))
        count = np.bincount(owners[valid], minlength=len(cell_ids))
        with np.errstate(invalid="ignore", divide="ignore"):
            cells[name] = np.where(count > 0, total / count, np.nan)
        samples[name] = values[valid]
        sample_cells[name] = owners[valid]
        if name == "HAND":
            n_valid = count
    cells["n_valid"] = n_valid.astype(int)
    return CellFlood(cells=cells, samples=samples, sample_cells=sample_cells)
