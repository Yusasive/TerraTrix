"""Heat indicators for every ERA5-Land pixel, one crop and planting bucket (ARCHITECTURE §8.5).

Each pixel takes its zone, and each year's onset, from the nearest CHIRPS pixel, so
heat windows move with the same onsets as the rainfall windows. Hot days are counted
over the crop's sensitive stage only (methodology §5.3).

Two diagnostics support review item R14 (is the 35 °C maize limit ever reached?):
STAGE_TMAX_MEAN, the mean Tmax over the sensitive stage, and HEAT_DAYS_DIAG, mean
hot days above a lower diagnostic limit. Neither is used in scoring.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import numpy.typing as npt
import xarray as xr

from terratrix_pipeline.compute.rainfall import window_starts, zone_group_names
from terratrix_pipeline.compute.review import Panel, write_review
from terratrix_pipeline.prepare.aez import read_zones
from terratrix_scoring import Calendars, Crop, PlantingBucket
from terratrix_scoring.aez import ZONE_ORDER
from terratrix_scoring.calendars import ZoneGroup
from terratrix_scoring.indicators import aggregate_heat, hot_days

log = logging.getLogger(__name__)

DIAGNOSTIC_LIMIT_C = 33.0


def era5_path(era5_dir: Path, year: int) -> Path:
    return era5_dir / f"era5land_tmax_{year}.nc"


def nearest_index(
    source: npt.NDArray[np.float64], target: npt.NDArray[np.float64]
) -> npt.NDArray[np.intp]:
    """Index into `source` of the nearest value for each value of `target`."""
    return np.abs(source[None, :] - target[:, None]).argmin(axis=1)


def _load_pixels(path: Path, mask: npt.NDArray[np.bool_]) -> npt.NDArray[np.float32]:
    with xr.open_dataset(path, engine="h5netcdf") as ds:
        return np.ascontiguousarray(ds["tmax"].values[:, mask].T)


def compute_heat(
    era5_dir: Path,
    aez_path: Path,
    rainfall_path: Path | None,
    cal: Calendars,
    crop: Crop,
    bucket: PlantingBucket,
    years: range,
    *,
    diagnostic_limit_c: float = DIAGNOSTIC_LIMIT_C,
) -> xr.Dataset:
    with xr.open_dataset(era5_path(era5_dir, years[0]), engine="h5netcdf") as first:
        lat, lon = first.lat.values, first.lon.values
        has_data = np.isfinite(first["tmax"].values).any(axis=0)

    # Zone (and onset) from the nearest CHIRPS pixel.
    zone_c, clat, clon = read_zones(aez_path)
    rows, cols = nearest_index(clat, lat), nearest_index(clon, lon)
    zone = zone_c[np.ix_(rows, cols)]
    mask = (zone >= 0) & has_data
    groups = np.array([cal.group_of(ZONE_ORDER[z]) for z in zone[mask]])
    n_pix, n_years = int(mask.sum()), len(years)

    onsets = np.full((n_pix, n_years), np.nan)
    if rainfall_path is not None:
        with xr.open_dataset(rainfall_path, engine="h5netcdf") as rain:
            missing = sorted(set(years) - {int(y) for y in rain.year.values})
            if missing:
                raise ValueError(f"{rainfall_path.name} has no onsets for {missing}")
            for yi, year in enumerate(years):
                onsets[:, yi] = rain["ONSET"].sel(year=year).values[np.ix_(rows, cols)][mask]

    ccal = cal.crops[crop]
    stage = ccal.sensitive_stage
    stage_days = np.arange(stage.start_day, stage.end_day + 1)
    hot = np.full((n_pix, n_years), np.nan)
    hot_diag = np.full((n_pix, n_years), np.nan)
    stage_mean = np.full((n_pix, n_years), np.nan)

    for yi, year in enumerate(years):
        parts = [_load_pixels(era5_path(era5_dir, year), mask)]
        following = era5_path(era5_dir, year + 1)
        if following.exists():
            parts.append(_load_pixels(following, mask))
        series = np.concatenate(parts, axis=1)

        for group in ZoneGroup:
            pix = groups == group
            if not pix.any() or bucket not in ccal.groups[group].buckets:
                continue
            start = window_starts(year, cal, crop, bucket, group, onsets[pix, yi])
            idx = start[:, None] + stage_days
            inside = idx < series.shape[1]
            window = np.take_along_axis(series[pix], np.minimum(idx, series.shape[1] - 1), axis=1)
            window = np.where(inside, window, np.nan)
            hot[pix, yi] = hot_days(window, ccal.heat_threshold_c)
            hot_diag[pix, yi] = hot_days(window, diagnostic_limit_c)
            stage_mean[pix, yi] = window.mean(axis=1)
        log.info("%d: sensitive stages placed for %d pixels", year, n_pix)

    values, pvals = aggregate_heat(hot)

    def grid(flat: npt.NDArray[np.float64]) -> npt.NDArray[np.float32]:
        out = np.full(mask.shape, np.nan, dtype=np.float32)
        out[mask] = flat
        return out

    data: dict[str, tuple[tuple[str, ...], npt.NDArray[np.float32]]] = {
        code: (("lat", "lon"), grid(v)) for code, v in values.items()
    }
    data["HEAT_TREND_P"] = (("lat", "lon"), grid(pvals["HEAT_TREND"]))
    with np.errstate(invalid="ignore"):
        data["STAGE_TMAX_MEAN"] = (("lat", "lon"), grid(np.nanmean(stage_mean, axis=1)))
        data["HEAT_DAYS_DIAG"] = (("lat", "lon"), grid(np.nanmean(hot_diag, axis=1)))
    data["ZONE"] = (("lat", "lon"), np.where(mask, zone, -1).astype(np.float32))
    return xr.Dataset(
        data,
        coords={"lat": lat, "lon": lon},
        attrs={
            "crop": crop.value,
            "bucket": bucket.value,
            "years": f"{years[0]}-{years[-1]} ({n_years} seasons)",
            "calendar_version": cal.calendar_version,
            "heat_threshold_c": ccal.heat_threshold_c,
            "diagnostic_limit_c": diagnostic_limit_c,
            "sensitive_stage": f"{stage.name}, days {stage.start_day} to {stage.end_day}",
            "onsets": "from rainfall stage" if rainfall_path else "none (nominal dates)",
            "source": "ERA5-Land daily maximum 2 m temperature",
        },
    )


def panels(ds: xr.Dataset) -> tuple[Panel, ...]:
    limit = ds.attrs["heat_threshold_c"]
    diag = ds.attrs["diagnostic_limit_c"]
    return (
        ("HEAT_DAYS", f"Heat days > {limit:g}°C in stage (mean)", "OrRd"),
        ("HEAT_FREQ", "Share of seasons with ≥ 5 heat days", "OrRd"),
        ("HEAT_TREND", "Heat-day trend (days per season)", "RdBu_r"),
        ("STAGE_TMAX_MEAN", "Mean Tmax in sensitive stage (°C)", "inferno"),
        ("HEAT_DAYS_DIAG", f"Diagnostic: days > {diag:g}°C (mean)", "OrRd"),
    )


def run(
    era5_dir: Path,
    aez_path: Path,
    rainfall_path: Path | None,
    out_dir: Path,
    cal: Calendars,
    crop: Crop,
    bucket: PlantingBucket,
    years: range,
    reference_csv: Path | None,
) -> Path:
    ds = compute_heat(era5_dir, aez_path, rainfall_path, cal, crop, bucket, years)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{crop.value}_{bucket.value}_{len(years)}y_heat"
    nc = out_dir / f"{stem}.nc"
    ds.to_netcdf(nc, engine="h5netcdf")
    groups = zone_group_names(np.nan_to_num(ds["ZONE"].values, nan=-1).astype(np.int8), cal)
    title = (
        f"{crop.value.title()} {bucket.value} bucket, heat during {ds.attrs['sensitive_stage']}, "
        f"ERA5-Land {ds.attrs['years']}"
    )
    write_review(ds, groups, panels(ds), title, out_dir, stem, reference_csv)
    log.info("wrote %s", nc)
    return nc
