"""CHIRPS ingest against small synthetic GeoTIFFs (no network)."""

import gzip
from datetime import date
from pathlib import Path

import numpy as np
import pytest
import xarray as xr
from rasterio.io import MemoryFile
from rasterio.transform import from_origin

from terratrix_pipeline.ingest import chirps
from terratrix_pipeline.regions import BBox

# A 0.05-degree grid like CHIRPS Africa, but only 0E..10E, 0N..10N (200 x 200).
RES = 0.05
TRANSFORM = from_origin(0.0, 10.0, RES, RES)


def _tif_gz(values: np.ndarray) -> bytes:
    profile = {
        "driver": "GTiff",
        "width": values.shape[1],
        "height": values.shape[0],
        "count": 1,
        "dtype": "float32",
        "crs": "EPSG:4326",
        "transform": TRANSFORM,
        "nodata": -9999.0,
    }
    with MemoryFile() as mem:
        with mem.open(**profile) as ds:
            ds.write(values.astype(np.float32), 1)
        return gzip.compress(mem.read())


def _grid(fill: float = 0.0) -> np.ndarray:
    # Value encodes position: row * 1000 + col, so clipping errors are visible.
    rows, cols = np.mgrid[0:200, 0:200]
    return (rows * 1000 + cols).astype(np.float32) + fill


def test_day_url() -> None:
    assert chirps.day_url(date(2020, 6, 5)) == (
        "https://data.chc.ucsb.edu/products/CHIRPS-2.0/africa_daily/tifs/p05/2020/"
        "chirps-v2.0.2020.06.05.tif.gz"
    )


def test_clip_selects_overlapping_pixels() -> None:
    # 2.4E..3.0E, 4.0N..4.5N -> cols 48..59, rows 110..119 (row 0 is at 10N).
    out = chirps.clip(_tif_gz(_grid()), BBox(west=2.4, south=4.0, east=3.0, north=4.5))
    assert out.precip.shape == (10, 12)
    assert out.precip[0, 0] == 110 * 1000 + 48
    assert out.lon[0] == pytest.approx(2.425)
    assert out.lat[0] == pytest.approx(4.475)
    assert np.all(np.diff(out.lat) < 0)


def test_clip_partial_pixels_are_included() -> None:
    out = chirps.clip(_tif_gz(_grid()), BBox(west=2.41, south=4.01, east=2.49, north=4.09))
    assert out.precip.shape == (2, 2)  # touches cols 48..49, rows 118..119


def test_clip_nodata_becomes_nan() -> None:
    values = _grid()
    values[115, 50] = -9999.0
    out = chirps.clip(_tif_gz(values), BBox(west=2.4, south=4.0, east=3.0, north=4.5))
    assert np.isnan(out.precip[5, 2])
    assert np.isnan(out.precip).sum() == 1


def test_clip_outside_grid_rejected() -> None:
    with pytest.raises(ValueError, match="overlap"):
        chirps.clip(_tif_gz(_grid()), BBox(west=20, south=20, east=21, north=21))


def test_ingest_year_writes_netcdf_and_skips_existing(tmp_path: Path) -> None:
    calls: list[date] = []

    def fake_fetch(day: date) -> bytes:
        calls.append(day)
        return _tif_gz(_grid(fill=day.timetuple().tm_yday))

    bbox = BBox(west=2.4, south=4.0, east=3.0, north=4.5)
    path = chirps.ingest_year(2024, tmp_path, bbox, fake_fetch, workers=4)

    assert path.name == "chirps_v2.0_2024.nc"
    assert len(calls) == 366  # leap year
    with xr.open_dataset(path, engine="h5netcdf") as ds:
        assert ds["precip"].shape == (366, 10, 12)
        assert str(ds.time.values[0])[:10] == "2024-01-01"
        assert str(ds.time.values[-1])[:10] == "2024-12-31"
        # Day 32 (1 Feb) adds 32 to every pixel.
        assert float(ds["precip"][31, 0, 0]) == 110 * 1000 + 48 + 32
        assert ds["precip"].attrs["units"] == "mm/day"

    calls.clear()
    chirps.ingest_year(2024, tmp_path, bbox, fake_fetch)
    assert calls == []
    assert not list(tmp_path.glob("*.part"))
