"""Heat stage on a tiny synthetic grid (no network)."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from terratrix_pipeline.compute import heat
from terratrix_scoring import Crop, PlantingBucket, Zone, load_calendars
from terratrix_scoring.aez import ZONE_ORDER

CAL = load_calendars("1.0")
YEARS = range(2001, 2013)
ERA_LAT, ERA_LON = np.array([12.0, 7.0]), np.array([8.0, 8.1])
CH_LAT, CH_LON = np.array([12.0, 7.0]), np.array([8.0, 8.05, 8.1])


def _write_era5(directory: Path) -> Path:
    directory.mkdir()
    for year in YEARS:
        time = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")
        tmax = np.full((len(time), 2, 2), 30.0, dtype=np.float32)
        # North maize MAIN: planting 15 Jun, flowering 55..75 days later = 9 to 29 Aug.
        hot = (time >= f"{year}-08-09") & (time <= f"{year}-08-13")
        tmax[hot, 0, :] = 40.0
        tmax[:, 1, 1] = np.nan  # sea
        xr.Dataset(
            {"tmax": (("time", "lat", "lon"), tmax)},
            coords={"time": time, "lat": ERA_LAT, "lon": ERA_LON},
        ).to_netcdf(directory / f"era5land_tmax_{year}.nc", engine="h5netcdf")
    return directory


def _write_aez(path: Path) -> Path:
    zone = np.array(
        [[ZONE_ORDER.index(Zone.SUDAN_SAVANNA)] * 3, [ZONE_ORDER.index(Zone.HUMID_FOREST)] * 3],
        dtype=np.int8,
    )
    xr.Dataset({"zone": (("lat", "lon"), zone)}, coords={"lat": CH_LAT, "lon": CH_LON}).to_netcdf(
        path, engine="h5netcdf"
    )
    return path


def _write_onsets(path: Path, onset: float) -> Path:
    grid = np.full((len(YEARS), 2, 3), onset, dtype=np.float32)
    xr.Dataset(
        {"ONSET": (("year", "lat", "lon"), grid)},
        coords={"year": list(YEARS), "lat": CH_LAT, "lon": CH_LON},
    ).to_netcdf(path, engine="h5netcdf")
    return path


def test_nearest_index() -> None:
    assert list(heat.nearest_index(CH_LON, ERA_LON)) == [0, 2]


def test_hot_days_counted_in_sensitive_stage(tmp_path: Path) -> None:
    era5 = _write_era5(tmp_path / "era5")
    aez = _write_aez(tmp_path / "aez.nc")
    ds = heat.compute_heat(era5, aez, None, CAL, Crop.MAIZE, PlantingBucket.MAIN, YEARS)
    assert float(ds["HEAT_DAYS"][0, 0]) == pytest.approx(5.0)  # north: 5 days at 40 °C
    assert float(ds["HEAT_FREQ"][0, 0]) == pytest.approx(1.0)  # every season has >= 5
    assert float(ds["HEAT_DAYS"][1, 0]) == 0.0  # south flowers 9 to 29 May: no hot days
    assert np.isnan(ds["HEAT_DAYS"][1, 1])  # sea
    assert float(ds["HEAT_DAYS_DIAG"][0, 0]) == pytest.approx(5.0)
    # 5 days at 40 and 16 at 30 over the 21-day stage.
    assert float(ds["STAGE_TMAX_MEAN"][0, 0]) == pytest.approx((5 * 40 + 16 * 30) / 21)
    assert ds.attrs["onsets"] == "none (nominal dates)"


def test_onset_moves_the_stage(tmp_path: Path) -> None:
    era5 = _write_era5(tmp_path / "era5")
    aez = _write_aez(tmp_path / "aez.nc")
    # North search starts 1 May; onset 55 days later is 25 Jun, 10 days after the nominal
    # 15 Jun, so flowering moves to 19 Aug to 8 Sep and misses the 9 to 13 Aug heat.
    onsets = _write_onsets(tmp_path / "rain.nc", 55.0)
    ds = heat.compute_heat(era5, aez, onsets, CAL, Crop.MAIZE, PlantingBucket.MAIN, YEARS)
    assert float(ds["HEAT_DAYS"][0, 0]) == 0.0


def test_missing_onset_years_rejected(tmp_path: Path) -> None:
    era5 = _write_era5(tmp_path / "era5")
    aez = _write_aez(tmp_path / "aez.nc")
    onsets = _write_onsets(tmp_path / "rain.nc", 55.0)
    with pytest.raises(ValueError, match="no onsets for"):
        heat.compute_heat(
            era5, aez, onsets, CAL, Crop.MAIZE, PlantingBucket.MAIN, range(2001, 2014)
        )


def test_run_writes_review_outputs(tmp_path: Path) -> None:
    era5 = _write_era5(tmp_path / "era5")
    aez = _write_aez(tmp_path / "aez.nc")
    nc = heat.run(
        era5, aez, None, tmp_path / "out", CAL, Crop.MAIZE, PlantingBucket.MAIN, YEARS, None
    )
    assert nc.name == "maize_MAIN_12y_heat.nc"
    for suffix in ("maps.png", "distributions.png", "summary.txt"):
        assert (tmp_path / "out" / f"maize_MAIN_12y_heat_{suffix}").stat().st_size > 0
