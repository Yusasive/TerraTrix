"""Cell-level flood indicators sampled from a small synthetic flood stack."""

import h3
import numpy as np
import rasterio
from rasterio.transform import from_origin

from terratrix_pipeline.compute import flood_cells
from terratrix_scoring.flood import ELEV_OFFSET, NODATA

PX = 1 / 3600
CELL = h3.latlng_to_cell(9.0, 7.5, 7)
EMPTY = h3.latlng_to_cell(11.0, 7.5, 7)  # inside no raster
HALF = h3.latlng_to_cell(9.0, 7.58, 7)  # straddles the sea edge at 7.58 E


def _stack(path, hand_dm: int = 50) -> None:  # type: ignore[no-untyped-def]
    """A raster over 8.9 to 9.1 N, 7.4 to 7.7 E: HAND constant, east half has no DEM."""
    west, north = 7.4, 9.1
    width, height = round(0.3 / PX), round(0.2 / PX)
    data = np.full((6, height, width), NODATA, dtype=np.uint16)
    data[0] = ELEV_OFFSET + 300
    data[1] = hand_dm
    data[2] = 250  # 2,500 m
    data[3] = 40
    # Everything east of 7.58 E is sea: no values.
    east = round((7.58 - west) / PX)
    data[:4, :, east:] = NODATA
    with rasterio.open(
        path,
        "w",
        driver="GTiff",
        width=width,
        height=height,
        count=6,
        dtype="uint16",
        crs="EPSG:4326",
        transform=from_origin(west, north, PX, PX),
        nodata=NODATA,
        tiled=True,
        blockxsize=256,
        blockysize=256,
    ) as dst:
        dst.write(data)


def test_cell_means_use_the_stack_scales(tmp_path) -> None:  # type: ignore[no-untyped-def]
    cog = tmp_path / "stack.tif"
    _stack(cog)
    result = flood_cells.cell_flood(cog, [CELL, EMPTY, HALF])
    cells = result.cells.set_index("cell_id")
    inside = cells.loc[CELL]
    assert inside["HAND"] == 5.0  # 50 decimetres
    assert inside["DIST_RIVER"] == 2500.0  # 250 x 10 m
    assert inside["GSW_OCC_500M"] == 40.0
    assert inside["n_valid"] == 49


def test_cells_without_data_are_nan_not_zero(tmp_path) -> None:  # type: ignore[no-untyped-def]
    cog = tmp_path / "stack.tif"
    _stack(cog)
    cells = flood_cells.cell_flood(cog, [CELL, EMPTY, HALF]).cells.set_index("cell_id")
    assert np.isnan(cells.loc[EMPTY, "HAND"])
    assert cells.loc[EMPTY, "n_valid"] == 0
    # A cell straddling the sea edge averages only its valid samples.
    assert 0 < cells.loc[HALF, "n_valid"] < 49
    assert cells.loc[HALF, "HAND"] == 5.0


def test_pooled_samples_feed_the_quantile_tables(tmp_path) -> None:  # type: ignore[no-untyped-def]
    cog = tmp_path / "stack.tif"
    _stack(cog)
    result = flood_cells.cell_flood(cog, [CELL, EMPTY, HALF])
    assert set(result.samples) == set(flood_cells.FLOOD_INDICATORS)
    assert (result.samples["HAND"] == 5.0).all()
    assert result.samples["HAND"].size == int(result.cells["n_valid"].sum())


def test_sample_points_are_49_per_cell() -> None:
    owners, coords = flood_cells.sample_points([CELL, EMPTY])
    assert np.bincount(owners).tolist() == [49, 49]
    assert coords.shape == (98, 2)
    centre_lat, centre_lon = h3.cell_to_latlng(CELL)
    near = coords[owners == 0]
    assert abs(near[:, 0].mean() - centre_lat) < 0.01
    assert abs(near[:, 1].mean() - centre_lon) < 0.01
