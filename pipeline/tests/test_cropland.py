"""Cropland fraction from a synthetic WorldCover-like tile."""

import h3
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin

from terratrix_pipeline.compute import cropland
from terratrix_pipeline.ingest import worldcover
from terratrix_pipeline.regions import NIGERIA, BBox

PX = 1 / 1200  # 10x coarser than WorldCover: enough for 65 m sample spacing, and fast to build
CELL = h3.latlng_to_cell(9.0, 7.5, 7)
# Tiles are split at the cell's own centre, so it straddles the boundary whatever H3 chose.
CENTRE_LON = round(h3.cell_to_latlng(CELL)[1] / PX) * PX


def _tile(path, *, west_half_cropland: bool, size_deg: float = 0.4):  # type: ignore[no-untyped-def]
    """Land cover over 8.8 to 9.2 N, 7.3 to 7.7 E: class 40 west of the cell centre (or everywhere), else 30."""
    west, north = 7.3, 9.2
    n = round(size_deg / PX)
    classes = np.full((n, n), 30, dtype=np.uint8)  # grassland
    cols = np.arange(n)
    if west_half_cropland:
        classes[:, cols * PX + west < CENTRE_LON] = 40
    else:
        classes[:, :] = 40
    with rasterio.open(
        path, "w", driver="GTiff", width=n, height=n, count=1, dtype="uint8",
        crs="EPSG:4326", transform=from_origin(west, north, PX, PX), tiled=True,
        blockxsize=256, blockysize=256,
    ) as dst:  # fmt: skip
        dst.write(classes, 1)
    return path


def test_fraction_is_the_share_of_the_cell_on_cropland(tmp_path) -> None:  # type: ignore[no-untyped-def]
    half = _tile(tmp_path / "half.tif", west_half_cropland=True)
    frac = (
        cropland.cropland_fractions([half], [CELL])
        .set_index("cell_id")
        .loc[CELL, "cropland_fraction"]
    )
    assert 0.35 < frac < 0.65  # the cell straddles the 7.5 E line

    full = _tile(tmp_path / "full.tif", west_half_cropland=False)
    assert cropland.cropland_fractions([full], [CELL]).iloc[0]["cropland_fraction"] == 1.0


def test_points_outside_every_tile_are_not_cropland(tmp_path) -> None:  # type: ignore[no-untyped-def]
    full = _tile(tmp_path / "full.tif", west_half_cropland=False)
    far = h3.latlng_to_cell(11.0, 7.5, 7)  # no tile there: open sea or no data
    result = cropland.cropland_fractions([full], [CELL, far]).set_index("cell_id")
    assert result.loc[far, "cropland_fraction"] == 0.0
    assert result.loc[CELL, "cropland_fraction"] == 1.0


def test_a_cell_split_between_two_tiles_reads_both(tmp_path) -> None:  # type: ignore[no-untyped-def]
    # The west tile is cropland up to the cell centre, the east tile grassland beyond it.
    west, east = tmp_path / "w.tif", tmp_path / "e.tif"
    n_w = round((CENTRE_LON - 7.3) / PX)
    n_e = round((7.7 - CENTRE_LON) / PX)
    for path, left, value, width in ((west, 7.3, 40, n_w), (east, CENTRE_LON, 30, n_e)):
        with rasterio.open(
            path, "w", driver="GTiff", width=width, height=round(0.4 / PX), count=1, dtype="uint8",
            crs="EPSG:4326", transform=from_origin(left, 9.2, PX, PX),
        ) as dst:  # fmt: skip
            dst.write(np.full((round(0.4 / PX), width), value, dtype=np.uint8), 1)
    frac = cropland.cropland_fractions([west, east], [CELL]).iloc[0]["cropland_fraction"]
    assert 0.35 < frac < 0.65


def test_343_children_per_cell() -> None:
    owners, coords = cropland.child_points([CELL])
    assert len(owners) == 343
    assert coords.shape == (343, 2)


def test_worldcover_tile_names_and_coverage() -> None:
    assert worldcover.tile_name(6, 3) == "ESA_WorldCover_10m_2021_v200_N06E003_Map.tif"
    assert worldcover.tile_name(-3, -6) == "ESA_WorldCover_10m_2021_v200_S03W006_Map.tif"
    found = worldcover.tiles(NIGERIA)
    assert (3, 0) in found  # south-west corner of the country's buffer
    assert (12, 12) in found  # north-east
    assert all(lat % 3 == 0 and lon % 3 == 0 for lat, lon in found)
    assert len(found) == 20
    assert worldcover.tiles(BBox(7.0, 7.0, 8.0, 8.0)) == [(6, 6)]


def test_threshold_matches_the_architecture() -> None:
    assert pytest.approx(0.05) == cropland.MIN_CROPLAND_FRACTION
