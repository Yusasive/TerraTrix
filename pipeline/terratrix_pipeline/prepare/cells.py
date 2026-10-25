"""H3 resolution-7 cell index for Nigeria (ARCHITECTURE §8.4, stage 3).

Every cell whose centre lies in Nigeria or within about 1 km of the border gets:
centroid, boundary, state, LGA, AEZ, the CHIRPS and ERA5-Land pixel that serves it,
and two flags that tell the API when to run an exact PostGIS check:
- is_border: the cell is not fully inside Nigeria;
- is_lga_split: the cell overlaps more than one LGA.

Cells whose centre falls on a CHIRPS sea pixel (coast, lagoons) use the nearest
land pixel, so every cell has climate values.

Cropland fraction (ESA WorldCover) is not ingested yet and stays empty (M1-A2).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import h3
import numpy as np
import numpy.typing as npt
import pandas as pd
import shapely
import xarray as xr

from terratrix_pipeline.ingest.boundaries import Boundaries
from terratrix_pipeline.prepare.aez import read_zones
from terratrix_scoring.aez import ZONE_ORDER

log = logging.getLogger(__name__)

RESOLUTION = 7
BORDER_BUFFER_DEG = 0.01  # about 1.1 km


@dataclass(frozen=True)
class Grid:
    """A regular lat/lon grid; pixel index = row * len(lon) + col."""

    lat: npt.NDArray[np.float64]
    lon: npt.NDArray[np.float64]

    def nearest(
        self, lat: npt.NDArray[np.float64], lon: npt.NDArray[np.float64]
    ) -> npt.NDArray[np.int64]:
        rows = np.abs(self.lat[None, :] - lat[:, None]).argmin(axis=1)
        cols = np.abs(self.lon[None, :] - lon[:, None]).argmin(axis=1)
        return (rows * len(self.lon) + cols).astype(np.int64)

    def coords(
        self, index: npt.NDArray[np.int64]
    ) -> tuple[npt.NDArray[np.float64], npt.NDArray[np.float64]]:
        return self.lat[index // len(self.lon)], self.lon[index % len(self.lon)]


def cells_covering(country: shapely.Geometry) -> list[str]:
    area = country.buffer(BORDER_BUFFER_DEG)
    return sorted(h3.geo_to_cells(area.__geo_interface__, RESOLUTION))


def _snap_to_land(
    pixel: npt.NDArray[np.int64], valid: npt.NDArray[np.bool_], grid: Grid
) -> npt.NDArray[np.int64]:
    """Replace pixels without data by the nearest pixel with data."""
    bad = ~valid.ravel()[pixel]
    if not bad.any():
        return pixel
    land = np.flatnonzero(valid.ravel())
    land_lat, land_lon = grid.coords(land)
    lat, lon = grid.coords(pixel[bad])
    dist = (land_lat[None, :] - lat[:, None]) ** 2 + (land_lon[None, :] - lon[:, None]) ** 2
    out = pixel.copy()
    out[bad] = land[dist.argmin(axis=1)]
    return out


def build_cell_index(
    boundaries: Boundaries, aez_path: Path, era5_grid: Grid, *, cells: list[str] | None = None
) -> pd.DataFrame:
    ids = cells if cells is not None else cells_covering(boundaries.country)
    log.info("cell index: %d H3 res-%d cells", len(ids), RESOLUTION)
    centres = np.array([h3.cell_to_latlng(c) for c in ids])
    lat, lon = centres[:, 0], centres[:, 1]
    # Most cells have 6 corners, some near icosahedron edges more, so build one by one.
    polygons = np.array(
        [shapely.Polygon([(lng, la) for la, lng in h3.cell_to_boundary(c)]) for c in ids]
    )
    points = shapely.points(lon, lat)

    # LGA and state at the centre; cells just outside the border take the nearest LGA.
    lga_tree = shapely.STRtree([a.geometry for a in boundaries.lgas])
    point_idx, lga_idx = lga_tree.query(points, predicate="within")
    lga_of = np.full(len(ids), -1)
    lga_of[point_idx] = lga_idx
    missing = np.flatnonzero(lga_of < 0)
    if missing.size:
        lga_of[missing] = lga_tree.query_nearest(points[missing], all_matches=False)[1]
    lga_names = np.array([boundaries.lgas[i].name for i in lga_of])
    state_names = np.array([boundaries.lgas[i].state or "" for i in lga_of])

    # Flags for the exact checks the API runs on a few percent of requests.
    country = boundaries.country
    shapely.prepare(country)
    is_border = ~shapely.contains(country, polygons)
    cell_idx, _ = lga_tree.query(polygons, predicate="intersects")
    is_lga_split = np.bincount(cell_idx, minlength=len(ids)) > 1

    # CHIRPS pixel (and AEZ) from the AEZ grid, which is the CHIRPS grid.
    zone, z_lat, z_lon = read_zones(aez_path)
    chirps_grid = Grid(z_lat, z_lon)
    chirps_px = _snap_to_land(chirps_grid.nearest(lat, lon), zone >= 0, chirps_grid)
    aez = np.array([ZONE_ORDER[z].value for z in zone.ravel()[chirps_px]])
    era5_px = era5_grid.nearest(lat, lon)

    return pd.DataFrame(
        {
            "cell_id": ids,
            "lat": lat,
            "lon": lon,
            "boundary_wkt": shapely.to_wkt(polygons, rounding_precision=6),
            "state": state_names,
            "lga": lga_names,
            "aez": aez,
            "chirps_px": chirps_px,
            "era5_px": era5_px,
            "is_border": is_border,
            "is_lga_split": is_lga_split,
        }
    )


def era5_grid_from(era5_dir: Path) -> Grid:
    path = next(iter(sorted(era5_dir.glob("era5land_tmax_*.nc"))), None)
    if path is None:
        raise FileNotFoundError(f"no ERA5-Land files in {era5_dir}")
    with xr.open_dataset(path, engine="h5netcdf") as ds:
        return Grid(ds.lat.values, ds.lon.values)


def run(boundaries: Boundaries, aez_path: Path, era5_dir: Path, out_path: Path) -> pd.DataFrame:
    cells = build_cell_index(boundaries, aez_path, era5_grid_from(era5_dir))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cells.to_csv(out_path, index=False, compression="gzip")
    log.info(
        "wrote %s: %d cells, %d border, %d LGA-split",
        out_path,
        len(cells),
        int(cells.is_border.sum()),
        int(cells.is_lga_split.sum()),
    )
    return cells
