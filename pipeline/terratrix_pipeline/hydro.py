"""Terrain hydrology on a DEM grid: conditioning, D8 flow, accumulation, HAND, Strahler order.

Used by the flood terrain stage (ARCHITECTURE §8.6). Numba keeps a 25-million-cell
tile to seconds. Neighbour codes 0..7 run clockwise from east; -1 means the cell
drains off the grid (edge, coast or a no-data area).

References:
- Barnes, Lehman, Mulla (2014), Priority-Flood: an optimal depression-filling and
  watershed-labeling algorithm (the "+epsilon" variant leaves no flats).
- Renno et al. (2008), HAND, a new terrain descriptor using SRTM-DEM.
"""

from __future__ import annotations

import heapq

import numba
import numpy as np
import numpy.typing as npt

# Clockwise from east: E, SE, S, SW, W, NW, N, NE.
DR = np.array([0, 1, 1, 1, 0, -1, -1, -1], dtype=np.int64)
DC = np.array([1, 1, 0, -1, -1, -1, 0, 1], dtype=np.int64)
NO_RECEIVER = -1
EPSILON = 1e-4  # metres added per step on filled flats, so every cell drains


@numba.njit(cache=True)
def _fill(
    dem: npt.NDArray[np.float64], valid: npt.NDArray[np.bool_], eps: float
) -> npt.NDArray[np.float64]:
    rows, cols = dem.shape
    out = dem.copy()
    closed = np.zeros(dem.shape, dtype=np.bool_)
    heap = [(0.0, np.int64(0))]
    heap.pop()
    # Seed with cells that can drain off the grid: the edge and cells next to no-data.
    for r in range(rows):
        for c in range(cols):
            if not valid[r, c]:
                continue
            outlet = r == 0 or c == 0 or r == rows - 1 or c == cols - 1
            if not outlet:
                for k in range(8):
                    if not valid[r + DR[k], c + DC[k]]:
                        outlet = True
                        break
            if outlet:
                closed[r, c] = True
                heapq.heappush(heap, (out[r, c], np.int64(r * cols + c)))
    while heap:
        z, idx = heapq.heappop(heap)
        r, c = idx // cols, idx % cols
        for k in range(8):
            nr, nc = r + DR[k], c + DC[k]
            if nr < 0 or nc < 0 or nr >= rows or nc >= cols or closed[nr, nc] or not valid[nr, nc]:
                continue
            closed[nr, nc] = True
            if out[nr, nc] <= z:
                out[nr, nc] = z + eps
            heapq.heappush(heap, (out[nr, nc], np.int64(nr * cols + nc)))
    return out


def fill_depressions(dem: npt.ArrayLike, eps: float = EPSILON) -> npt.NDArray[np.float64]:
    """Fill pits and flats so every valid cell has a downhill path off the grid. NaN = no data."""
    z = np.asarray(dem, dtype=np.float64)
    valid = np.isfinite(z)
    return np.where(valid, _fill(np.where(valid, z, 0.0), valid, eps), np.nan)


@numba.njit(cache=True)
def _flowdir(
    z: npt.NDArray[np.float64], dy: float, dx: npt.NDArray[np.float64]
) -> npt.NDArray[np.int8]:
    rows, cols = z.shape
    out = np.full(z.shape, NO_RECEIVER, dtype=np.int8)
    for r in range(rows):
        diag = np.sqrt(dy * dy + dx[r] * dx[r])
        for c in range(cols):
            if not np.isfinite(z[r, c]):
                continue
            best, best_k = 0.0, NO_RECEIVER
            for k in range(8):
                nr, nc = r + DR[k], c + DC[k]
                if nr < 0 or nc < 0 or nr >= rows or nc >= cols or not np.isfinite(z[nr, nc]):
                    continue
                dist = dx[r] if DR[k] == 0 else (dy if DC[k] == 0 else diag)
                slope = (z[r, c] - z[nr, nc]) / dist
                if slope > best:
                    best, best_k = slope, k
            out[r, c] = best_k
    return out


def flow_directions(filled: npt.ArrayLike, dy: float, dx: npt.ArrayLike) -> npt.NDArray[np.int8]:
    """D8 steepest descent. `dy` is the row spacing in metres, `dx` the column spacing per row."""
    return _flowdir(
        np.asarray(filled, dtype=np.float64), float(dy), np.asarray(dx, dtype=np.float64)
    )


@numba.njit(cache=True)
def _topological(fdir: npt.NDArray[np.int8]) -> npt.NDArray[np.int64]:
    """Cells ordered so every cell comes before the cell it drains into (Kahn's algorithm)."""
    rows, cols = fdir.shape
    indeg = np.zeros(rows * cols, dtype=np.int32)
    for r in range(rows):
        for c in range(cols):
            k = fdir[r, c]
            if k >= 0:
                indeg[(r + DR[k]) * cols + c + DC[k]] += 1
    order = np.empty(rows * cols, dtype=np.int64)
    head = tail = 0
    for i in range(rows * cols):
        if indeg[i] == 0:
            order[tail] = i
            tail += 1
    while head < tail:
        i = order[head]
        head += 1
        k = fdir[i // cols, i % cols]
        if k >= 0:
            j = (i // cols + DR[k]) * cols + i % cols + DC[k]
            indeg[j] -= 1
            if indeg[j] == 0:
                order[tail] = j
                tail += 1
    return order[:tail]


@numba.njit(cache=True)
def _accumulate(
    fdir: npt.NDArray[np.int8], order: npt.NDArray[np.int64]
) -> npt.NDArray[np.float64]:
    rows, cols = fdir.shape
    acc = np.ones(rows * cols, dtype=np.float64)
    for i in order:
        k = fdir[i // cols, i % cols]
        if k >= 0:
            acc[(i // cols + DR[k]) * cols + i % cols + DC[k]] += acc[i]
    return acc.reshape(rows, cols)


@numba.njit(cache=True)
def _hand(
    z: npt.NDArray[np.float64],
    fdir: npt.NDArray[np.int8],
    streams: npt.NDArray[np.bool_],
    order: npt.NDArray[np.int64],
) -> npt.NDArray[np.float64]:
    rows, cols = fdir.shape
    drain = np.full(rows * cols, np.nan)
    # Downstream first: a cell's drainage elevation is its receiver's.
    for n in range(order.size - 1, -1, -1):
        i = order[n]
        r, c = i // cols, i % cols
        if streams[r, c]:
            drain[i] = z[r, c]
        elif fdir[r, c] >= 0:
            drain[i] = drain[(r + DR[fdir[r, c]]) * cols + c + DC[fdir[r, c]]]
    return z - drain.reshape(rows, cols)


@numba.njit(cache=True)
def _strahler(
    fdir: npt.NDArray[np.int8], streams: npt.NDArray[np.bool_], order: npt.NDArray[np.int64]
) -> npt.NDArray[np.int16]:
    rows, cols = fdir.shape
    out = np.zeros(rows * cols, dtype=np.int16)
    max_in = np.zeros(rows * cols, dtype=np.int16)
    n_max = np.zeros(rows * cols, dtype=np.int16)
    for i in order:  # upstream first
        r, c = i // cols, i % cols
        if not streams[r, c]:
            continue
        if max_in[i] == 0:
            out[i] = 1
        else:
            out[i] = max_in[i] + 1 if n_max[i] >= 2 else max_in[i]
        k = fdir[r, c]
        if k >= 0:
            j = (r + DR[k]) * cols + c + DC[k]
            if out[i] > max_in[j]:
                max_in[j], n_max[j] = out[i], 1
            elif out[i] == max_in[j]:
                n_max[j] += 1
    return out.reshape(rows, cols)


def accumulation(
    fdir: npt.NDArray[np.int8],
) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.int64]]:
    """Upstream cell counts (each cell counts itself) and the topological order used."""
    order = _topological(fdir)
    return _accumulate(fdir, order), order


def hand(
    filled: npt.NDArray[np.float64],
    fdir: npt.NDArray[np.int8],
    streams: npt.NDArray[np.bool_],
    order: npt.NDArray[np.int64],
) -> npt.NDArray[np.float64]:
    """Height above the nearest drainage cell along the flow path (m); NaN if none is reached."""
    return _hand(np.asarray(filled, dtype=np.float64), fdir, streams, order)


def strahler(
    fdir: npt.NDArray[np.int8], streams: npt.NDArray[np.bool_], order: npt.NDArray[np.int64]
) -> npt.NDArray[np.int16]:
    """Strahler order on stream cells (0 elsewhere)."""
    return _strahler(fdir, streams, order)


def pixel_size_m(
    lat: npt.ArrayLike, deg_lat: float, deg_lon: float
) -> tuple[float, npt.NDArray[np.float64]]:
    """Row spacing (m) and per-row column spacing (m) of a regular lat/lon grid."""
    metres_per_deg = 111_320.0
    lat_arr = np.asarray(lat, dtype=np.float64)
    return abs(deg_lat) * metres_per_deg, np.abs(deg_lon) * metres_per_deg * np.cos(
        np.radians(lat_arr)
    )
