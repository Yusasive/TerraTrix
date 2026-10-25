"""H3 cell index on a small synthetic country (no downloads)."""

from pathlib import Path

import h3
import numpy as np
import pytest
import shapely
import xarray as xr

from terratrix_pipeline.ingest.boundaries import Area, Boundaries
from terratrix_pipeline.prepare import cells
from terratrix_scoring import Zone
from terratrix_scoring.aez import ZONE_ORDER

# A 0.3 x 0.3 degree "country" with two LGAs split at 8.15E, in two states.
COUNTRY = shapely.box(8.0, 12.0, 8.3, 12.3)
WEST = shapely.box(8.0, 12.0, 8.15, 12.3)
EAST = shapely.box(8.15, 12.0, 8.3, 12.3)
BOUNDS = Boundaries(
    country=COUNTRY,
    states=[Area("West State", None, WEST), Area("East State", None, EAST)],
    lgas=[Area("West LGA", "West State", WEST), Area("East LGA", "East State", EAST)],
    checksums={},
)


@pytest.fixture
def aez_path(tmp_path: Path) -> Path:
    # A 0.05-degree grid with the north-west pixel as sea (-1).
    lat = np.round(np.arange(12.375, 11.92, -0.05), 3)
    lon = np.round(np.arange(7.925, 8.38, 0.05), 3)
    zone = np.full((len(lat), len(lon)), ZONE_ORDER.index(Zone.SUDAN_SAVANNA), dtype=np.int8)
    zone[:, : len(lon) // 2] = ZONE_ORDER.index(Zone.SAHEL)
    zone[0:3, 0:3] = -1
    path = tmp_path / "aez.nc"
    xr.Dataset({"zone": (("lat", "lon"), zone)}, coords={"lat": lat, "lon": lon}).to_netcdf(
        path, engine="h5netcdf"
    )
    return path


ERA5 = cells.Grid(
    lat=np.round(np.arange(12.4, 11.9, -0.1), 2), lon=np.round(np.arange(7.9, 8.45, 0.1), 2)
)


def test_cell_index(aez_path: Path) -> None:
    df = cells.build_cell_index(BOUNDS, aez_path, ERA5)
    assert len(df) > 100
    assert df.cell_id.is_unique
    assert all(h3.get_resolution(c) == 7 for c in df.cell_id)
    assert set(df.state) == {"West State", "East State"}

    # Centres west of 8.15E are in the West LGA.
    assert (df[df.lon < 8.14].lga == "West LGA").all()
    assert (df[df.lon > 8.16].lga == "East LGA").all()

    # Cells straddling the LGA line are flagged; cells deep inside one LGA are not.
    straddling = df[(df.lon - 8.15).abs() < 0.005]
    assert straddling.is_lga_split.all()
    assert not df[(df.lon - 8.075).abs() < 0.01].is_lga_split.any()

    # Border flags only near the edge of the country.
    inner = df[(df.lat.between(12.05, 12.25)) & (df.lon.between(8.05, 8.25))]
    assert not inner.is_border.any()
    assert df.is_border.any()

    # The north-west sea pixels are never used: cells there snap to the nearest land pixel.
    zone = cells.read_zones(aez_path)[0].ravel()
    assert (zone[df.chirps_px.to_numpy()] >= 0).all()
    assert set(df.aez) == {"SAHEL", "SUDAN_SAVANNA"}


def test_grid_nearest_and_coords() -> None:
    grid = cells.Grid(lat=np.array([12.0, 11.9]), lon=np.array([8.0, 8.1, 8.2]))
    idx = grid.nearest(np.array([11.91, 12.04]), np.array([8.19, 7.99]))
    assert list(idx) == [5, 0]  # row 1 col 2, row 0 col 0
    lat, lon = grid.coords(idx)
    assert list(lat) == [11.9, 12.0]
    assert list(lon) == [8.2, 8.0]
