"""Nationwide rainfall stage on a tiny synthetic grid (no network)."""

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from terratrix_pipeline.compute import rainfall
from terratrix_scoring import Crop, PlantingBucket, Zone, load_calendars, season_window
from terratrix_scoring.aez import ZONE_ORDER
from terratrix_scoring.calendars import ZoneGroup

CAL = load_calendars("1.0")
LAT = np.array([12.0, 7.0])
LON = np.array([8.0, 8.05])


def _rainy_year(year: int, onset: date) -> np.ndarray:
    """Dry until `onset`, then 25 mm on the onset day and 5 mm every other day."""
    days = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")
    p = np.zeros(len(days), dtype=np.float32)
    start = (onset - date(year, 1, 1)).days
    p[start] = 25.0
    p[start + 1 :: 2] = 5.0
    return p


def test_place_windows_matches_season_window() -> None:
    year = 2020
    onset = date(2020, 6, 25)  # first wet day; north maize MAIN is 15 Jun
    series = np.stack([_rainy_year(year, onset), _rainy_year(year, onset)])
    windows, found = rainfall.place_windows(
        series, year, CAL, Crop.MAIZE, PlantingBucket.MAIN, ZoneGroup.NORTH
    )
    # The 3-day window starting 2 days before the 25 mm day already reaches 20 mm, so the
    # rule's onset is 23 Jun (search starts 1 May): the window moves +8 days from 15 Jun.
    rule_onset = onset - timedelta(days=2)
    assert list(found) == [(rule_onset - date(2020, 5, 1)).days] * 2
    expected = season_window(
        CAL, Crop.MAIZE, Zone.SUDAN_SAVANNA, PlantingBucket.MAIN, year, onset=rule_onset
    )
    first = (expected.start - date(year, 1, 1)).days
    assert windows.shape == (2, expected.days)
    np.testing.assert_array_equal(windows[0], series[0, first : first + expected.days])


def test_place_windows_without_onset_uses_nominal_date() -> None:
    series = np.zeros((1, 366), dtype=np.float32)  # no rain at all in 2020
    windows, found = rainfall.place_windows(
        series, 2020, CAL, Crop.MAIZE, PlantingBucket.MAIN, ZoneGroup.NORTH
    )
    assert np.isnan(found[0])
    assert windows.shape == (1, 120)


def test_place_windows_past_end_of_data_is_nan() -> None:
    # Cassava LATE in the south starts 1 May and runs 180 days: inside one year, but a
    # SECOND-style late window can run past 31 Dec when the next year is missing.
    series = np.ones((1, 365), dtype=np.float32)
    windows, _ = rainfall.place_windows(
        series, 2021, CAL, Crop.MAIZE, PlantingBucket.SECOND, ZoneGroup.SOUTH
    )
    assert not np.isnan(windows).any()  # 15 Aug + 100 days ends 22 Nov
    short = series[:, :300]
    windows, _ = rainfall.place_windows(
        short, 2021, CAL, Crop.MAIZE, PlantingBucket.SECOND, ZoneGroup.SOUTH
    )
    assert np.isnan(windows).sum() == 100 - (300 - (date(2021, 8, 15) - date(2021, 1, 1)).days)


def _write_inputs(tmp_path: Path, years: range) -> tuple[Path, Path]:
    chirps_dir = tmp_path / "chirps"
    chirps_dir.mkdir()
    rng = np.random.default_rng(0)
    for year in years:
        days = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")
        north = _rainy_year(year, date(year, 6, 1) + timedelta(days=int(rng.integers(0, 20))))
        south = _rainy_year(year, date(year, 3, 10) + timedelta(days=int(rng.integers(0, 20))))
        south = south * 2  # wetter
        precip = np.zeros((len(days), 2, 2), dtype=np.float32)
        precip[:, 0, :] = north[:, None]
        precip[:, 1, 0] = south
        precip[:, 1, 1] = np.nan  # sea
        xr.Dataset(
            {"precip": (("time", "lat", "lon"), precip)},
            coords={"time": days, "lat": LAT, "lon": LON},
        ).to_netcdf(chirps_dir / f"chirps_v2.0_{year}.nc", engine="h5netcdf")
    zone = np.array(
        [
            [ZONE_ORDER.index(Zone.SUDAN_SAVANNA)] * 2,
            [ZONE_ORDER.index(Zone.HUMID_FOREST), -1],
        ],
        dtype=np.int8,
    )
    aez_path = tmp_path / "aez.nc"
    xr.Dataset({"zone": (("lat", "lon"), zone)}, coords={"lat": LAT, "lon": LON}).to_netcdf(
        aez_path, engine="h5netcdf"
    )
    return chirps_dir, aez_path


def test_compute_rainfall_end_to_end(tmp_path: Path) -> None:
    years = range(2001, 2013)  # 12 seasons, enough for SPI
    chirps_dir, aez_path = _write_inputs(tmp_path, years)
    nc = rainfall.run(
        chirps_dir, aez_path, tmp_path / "out", CAL, Crop.MAIZE, PlantingBucket.MAIN, years, None
    )
    ds = xr.open_dataset(nc, engine="h5netcdf")
    assert ds.attrs["years"] == "2001-2012 (12 seasons)"
    assert np.isnan(ds["RAIN_SEASON"][1, 1])  # sea
    north, south = float(ds["RAIN_SEASON"][0, 0]), float(ds["RAIN_SEASON"][1, 0])
    assert south > north > 0
    assert float(ds["ONSET_FOUND_SHARE"][0, 0]) == pytest.approx(1.0)
    assert 0 < float(ds["ONSET_SD"][0, 0]) < 10
    # Per-year onsets are kept for the heat stage.
    assert ds["ONSET"].dims == ("year", "lat", "lon")
    assert list(ds.year.values) == list(years)
    assert np.isnan(ds["ONSET"][:, 1, 1]).all()  # sea
    for name in ("maps", "distributions"):
        assert (tmp_path / "out" / f"maize_MAIN_12y_rainfall_{name}.png").stat().st_size > 0
    assert (
        "Median by zone group"
        in (tmp_path / "out" / "maize_MAIN_12y_rainfall_summary.txt").read_text()
    )
