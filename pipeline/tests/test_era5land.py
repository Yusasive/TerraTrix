"""ERA5-Land ingest with a fake CDS client (no network, no API key)."""

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest
import xarray as xr

from terratrix_pipeline.ingest import era5land
from terratrix_pipeline.regions import NIGERIA


def _fake_cds_file(year: int, target: Path, *, days: int | None = None) -> None:
    """Write a file shaped like the CDS output: valid_time/latitude/longitude, t2m in K."""
    time = pd.date_range(f"{year}-01-01", f"{year}-12-31", freq="D")[:days]
    lat = np.array([4.0, 9.0, 14.0])  # ascending, unlike our convention
    lon = np.array([3.0, 8.0])
    t2m = np.full((len(time), 3, 2), 303.15, dtype=np.float32)  # 30 °C
    xr.Dataset(
        {"t2m": (("valid_time", "latitude", "longitude"), t2m, {"units": "K"})},
        coords={"valid_time": time, "latitude": lat, "longitude": lon, "number": 0},
    ).to_netcdf(target)


def test_request_matches_cds_form() -> None:
    req = era5land.request_for(2020, NIGERIA)
    assert req["daily_statistic"] == "daily_maximum"
    assert req["time_zone"] == "utc+01:00"
    assert req["frequency"] == "1_hourly"
    assert req["area"] == [14.2, 2.4, 4.0, 15.0]  # north, west, south, east
    assert len(req["month"]) == 12
    assert len(req["day"]) == 31


def test_ingest_year_normalizes_and_skips_existing(tmp_path: Path) -> None:
    calls: list[dict[str, Any]] = []

    def fake_retrieve(request: dict[str, Any], target: Path) -> None:
        calls.append(request)
        _fake_cds_file(int(request["year"]), target)

    path = era5land.ingest_year(2020, tmp_path, NIGERIA, fake_retrieve)
    assert path.name == "era5land_tmax_2020.nc"
    with xr.open_dataset(path, engine="h5netcdf") as ds:
        assert ds["tmax"].dims == ("time", "lat", "lon")
        assert ds.sizes["time"] == 366
        assert float(ds["tmax"][0, 0, 0]) == pytest.approx(30.0)
        assert ds["tmax"].attrs["units"] == "degC"
        assert list(ds.lat.values) == [14.0, 9.0, 4.0]  # north first, like CHIRPS
        assert "Copernicus" in ds.attrs["attribution"]
    assert not list(tmp_path.glob(".*download*"))
    assert not list(tmp_path.glob("*.part"))

    era5land.ingest_year(2020, tmp_path, NIGERIA, fake_retrieve)
    assert len(calls) == 1


def test_incomplete_year_rejected(tmp_path: Path) -> None:
    def short(request: dict[str, Any], target: Path) -> None:
        _fake_cds_file(int(request["year"]), target, days=300)

    with pytest.raises(ValueError, match="300 days"):
        era5land.ingest_year(2021, tmp_path, NIGERIA, short)
    assert not era5land.year_path(tmp_path, 2021).exists()


def test_ingest_runs_years_in_parallel(tmp_path: Path) -> None:
    def fake(request: dict[str, Any], target: Path) -> None:
        _fake_cds_file(int(request["year"]), target)

    paths = era5land.ingest(range(2018, 2021), tmp_path, NIGERIA, retrieve=fake)
    assert [p.name for p in paths] == [f"era5land_tmax_{y}.nc" for y in (2018, 2019, 2020)]


def test_queue_limit_rejection_is_retried(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(era5land.time, "sleep", lambda s: None)
    attempts: list[int] = []

    def flaky(request: dict[str, Any], target: Path) -> None:
        attempts.append(1)
        if len(attempts) < 3:
            raise RuntimeError(
                "400 Client Error\nThe job has been rejected\n"
                "Maximum number queued requests for this dataset has been reached."
            )
        _fake_cds_file(int(request["year"]), target)

    era5land.ingest_year(2019, tmp_path, NIGERIA, flaky)
    assert len(attempts) == 3


def test_failed_year_does_not_stop_the_others(tmp_path: Path) -> None:
    def broken_2019(request: dict[str, Any], target: Path) -> None:
        if request["year"] == "2019":
            raise RuntimeError("server exploded")
        _fake_cds_file(int(request["year"]), target)

    with pytest.raises(era5land.IngestError, match="2019 \\(server exploded\\)") as err:
        era5land.ingest(range(2018, 2021), tmp_path, NIGERIA, retrieve=broken_2019)
    assert set(err.value.failed) == {2019}
    assert era5land.year_path(tmp_path, 2018).exists()
    assert era5land.year_path(tmp_path, 2020).exists()
