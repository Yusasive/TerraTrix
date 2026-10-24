"""AEZ stage on tiny synthetic CHIRPS years (no network)."""

from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from terratrix_pipeline.prepare import aez
from terratrix_scoring import Zone, load_calendars

CAL = load_calendars("1.0")
LAT = np.array([12.0, 7.0])  # a dry north pixel and a wet south pixel
LON = np.array([8.0, 8.05])


def _write_year(directory: Path, year: int) -> Path:
    time = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")
    doy = np.arange(len(time))
    precip = np.zeros((len(time), 2, 2), dtype=np.float32)
    precip[(doy >= 180) & (doy < 260), 0, :] = 8.0  # north: 80 wet days
    precip[(doy >= 60) & (doy < 330), 1, :] = 8.0  # south: 270 wet days
    precip[:, 1, 1] = np.nan  # sea pixel
    path = directory / f"chirps_v2.0_{year}.nc"
    xr.Dataset(
        {"precip": (("time", "lat", "lon"), precip)}, coords={"time": time, "lat": LAT, "lon": LON}
    ).to_netcdf(path, engine="h5netcdf")
    return path


def test_climatology_drops_29_feb_and_averages(tmp_path: Path) -> None:
    paths = [_write_year(tmp_path, 2023), _write_year(tmp_path, 2024)]  # 2024 is a leap year
    clim = aez.doy_climatology(paths)
    assert clim.shape == (365, 2, 2)
    assert clim.attrs["years"] == 2
    assert float(clim[200, 0, 0]) == 8.0
    assert np.isnan(clim[:, 1, 1]).all()


def test_build_aez_and_reference_check(tmp_path: Path) -> None:
    paths = [_write_year(tmp_path, y) for y in (2021, 2022)]
    ds = aez.build_aez(paths, CAL)
    zones = {int(ds.zone[i, j]) for i in range(2) for j in range(2)}
    assert -1 in zones  # sea
    north = aez.ZONE_ORDER[int(ds.zone[0, 0])]
    south = aez.ZONE_ORDER[int(ds.zone[1, 0])]
    # 8 mm days: the 31-day mean reaches 2.5 mm with 10 wet days, 6 days beyond each end.
    assert north is Zone.SUDAN_SAVANNA  # 80 + 12 + 20 = 112 days
    assert south is Zone.HUMID_FOREST  # 270 + 12 + 20 = 302 days
    assert ds.attrs["chirps_years"] == "2021-2022 (2 years)"

    csv_path = tmp_path / "ref.csv"
    csv_path.write_text(
        "name,latitude,longitude,expected_zone\n"
        "North,12.0,8.0,SUDAN_SAVANNA\n"
        "South,7.0,8.0,DERIVED_SAVANNA\n",
        encoding="utf-8",
    )
    checks = aez.check_reference(ds, csv_path)
    report = aez.summarize(checks, CAL)
    assert report.startswith(
        "Reference zones: exact 1/2, within one zone 2/2, same calendar group 2/2"
    )
    assert "South: LGP 302 -> HUMID_FOREST (expected DERIVED_SAVANNA)" in report


def test_run_writes_outputs(tmp_path: Path) -> None:
    chirps_dir = tmp_path / "chirps"
    chirps_dir.mkdir()
    _write_year(chirps_dir, 2022)
    nc = aez.run(chirps_dir, tmp_path / "out", CAL, reference_csv=None)
    assert nc.name == "aez_v1.0.nc"
    zone, _, _ = aez.read_zones(nc)
    assert zone.dtype == np.int8
    with xr.open_dataset(nc, engine="h5netcdf") as ds:
        assert ds["zone"].dtype == np.int8  # not decoded to float with NaN
    assert sorted(set(zone.ravel())) == [-1, 1, 5]  # sea, Sudan savanna, humid forest
    assert (tmp_path / "out" / "aez_v1.0.png").stat().st_size > 0
