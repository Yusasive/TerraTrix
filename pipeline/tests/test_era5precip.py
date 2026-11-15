"""ERA5 precipitation ingest with a fake CDS client (no network, no API key)."""

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from terratrix_pipeline.ingest import era5land, era5precip
from terratrix_pipeline.regions import NIGERIA


def _fake_cds_file(year: int, target: Path, *, units: str = "m", days: int | None = None) -> None:
    time = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")[:days]
    tp = np.full((len(time), 3, 2), 0.0125, dtype=np.float32)  # 12.5 mm
    tp[0, 0, 0] = -1e-9  # the CDS can return tiny negatives from rounding
    xr.Dataset(
        {"tp": (("valid_time", "latitude", "longitude"), tp, {"units": units})},
        coords={
            "valid_time": time,
            "latitude": np.array([4.0, 9.0, 14.0]),
            "longitude": np.array([3.0, 8.0]),
            "number": 0,
        },
    ).to_netcdf(target)


def test_request_uses_the_daily_sum_in_utc() -> None:
    req = era5precip.request_for(2001, NIGERIA)
    assert req["variable"] == ["total_precipitation"]
    assert req["daily_statistic"] == "daily_sum"
    assert req["time_zone"] == "utc+00:00"  # CHIRPS days are UTC
    assert req["product_type"] == "reanalysis"
    assert req["area"] == [14.2, 2.4, 4.0, 15.0]
    assert len(req["day"]) == 31
    assert era5precip.DATASET == "derived-era5-single-levels-daily-statistics"


def test_ingest_year_converts_to_millimetres(tmp_path: Path) -> None:
    calls: list[dict[str, Any]] = []

    def fake(request: dict[str, Any], target: Path) -> None:
        calls.append(request)
        _fake_cds_file(int(request["year"]), target)

    path = era5precip.ingest_year(2020, tmp_path, NIGERIA, fake)
    assert path.name == "era5_precip_2020.nc"
    with xr.open_dataset(path, engine="h5netcdf") as ds:
        assert ds["precip"].dims == ("time", "lat", "lon")
        assert ds.sizes["time"] == 366
        assert float(ds["precip"][1, 0, 0]) == pytest.approx(12.5)
        assert (
            float(ds["precip"].sel(lat=4.0, lon=3.0).isel(time=0)) == 0.0
        )  # tiny negative clipped
        assert ds["precip"].attrs["units"] == "mm"
        assert list(ds.lat.values) == [14.0, 9.0, 4.0]
        assert "Copernicus" in ds.attrs["attribution"]
    assert not list(tmp_path.glob(".*download*"))
    era5precip.ingest_year(2020, tmp_path, NIGERIA, fake)
    assert len(calls) == 1  # an existing year is skipped


def test_wrong_units_and_incomplete_years_are_rejected(tmp_path: Path) -> None:
    def bad_units(request: dict[str, Any], target: Path) -> None:
        _fake_cds_file(int(request["year"]), target, units="mm")

    with pytest.raises(ValueError, match="expected tp in m"):
        era5precip.ingest_year(2020, tmp_path, NIGERIA, bad_units)

    def short(request: dict[str, Any], target: Path) -> None:
        _fake_cds_file(int(request["year"]), target, days=300)

    with pytest.raises(ValueError, match="expected 366"):
        era5precip.ingest_year(2020, tmp_path / "b", NIGERIA, short)
    assert not (tmp_path / "b" / "era5_precip_2020.nc").exists()


def test_failed_years_are_reported_at_the_end(tmp_path: Path) -> None:
    def flaky(request: dict[str, Any], target: Path) -> None:
        if request["year"] == "2002":
            raise RuntimeError("boom")
        _fake_cds_file(int(request["year"]), target)

    with pytest.raises(era5land.IngestError, match="2002"):
        era5precip.ingest(range(2001, 2004), tmp_path, NIGERIA, retrieve=flaky)
    assert (tmp_path / "era5_precip_2001.nc").exists()
    assert (tmp_path / "era5_precip_2003.nc").exists()  # later years still ran
