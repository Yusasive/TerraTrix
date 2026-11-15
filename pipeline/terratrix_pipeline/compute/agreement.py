"""CHIRPS versus ERA5 seasonal rainfall agreement, per CHIRPS pixel (methodology §10).

For each pixel and season, both sources are summed over the same growing window (the
one the rainfall stage placed, moved by that year's onset). The agreement is the Pearson
correlation of the 30 seasonal totals, limited to 0 to 1. It feeds the confidence score
and the "CHIRPS-ERA5 correlation below 0.3" QA warning.

ERA5 is 0.25 degrees, CHIRPS 0.05: each CHIRPS pixel takes the nearest ERA5 pixel.
"""

from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import numpy.typing as npt
import xarray as xr

from terratrix_pipeline.compute.heat import nearest_index
from terratrix_pipeline.compute.rainfall import window_starts
from terratrix_pipeline.prepare.aez import read_zones
from terratrix_scoring import Calendars, Crop, PlantingBucket
from terratrix_scoring.aez import ZONE_ORDER
from terratrix_scoring.calendars import ZoneGroup

log = logging.getLogger(__name__)

MIN_SEASONS = 10  # fewer valid seasons than this gives no correlation


def window_totals(
    series: npt.NDArray[np.float32], start: npt.NDArray[np.int64], length: int
) -> npt.NDArray[np.float64]:
    """Rainfall total over `length` days from `start` (per pixel); NaN if the window is cut off."""
    idx = start[:, None] + np.arange(length)
    inside = (idx >= 0) & (idx < series.shape[1])
    days = np.take_along_axis(series, np.clip(idx, 0, series.shape[1] - 1), axis=1)
    days = np.where(inside, days, np.nan)
    return days.sum(axis=1, dtype=np.float64)  # NaN anywhere in the window gives NaN


def seasonal_correlation(
    a: npt.NDArray[np.float64], b: npt.NDArray[np.float64], *, min_seasons: int = MIN_SEASONS
) -> npt.NDArray[np.float64]:
    """Pearson correlation across seasons (columns) per pixel (rows); NaN if too few seasons
    or no variation in either series."""
    valid = np.isfinite(a) & np.isfinite(b)
    n = valid.sum(axis=1)
    a0, b0 = np.where(valid, a, 0.0), np.where(valid, b, 0.0)
    with np.errstate(invalid="ignore", divide="ignore"):
        ma = a0.sum(axis=1) / n
        mb = b0.sum(axis=1) / n
        da = np.where(valid, a - ma[:, None], 0.0)
        db = np.where(valid, b - mb[:, None], 0.0)
        r = (da * db).sum(axis=1) / np.sqrt((da**2).sum(axis=1) * (db**2).sum(axis=1))
    return np.where(n >= min_seasons, r, np.nan)


def _pixels(path: Path, mask: npt.NDArray[np.bool_], var: str) -> npt.NDArray[np.float32]:
    with xr.open_dataset(path, engine="h5netcdf") as ds:
        return np.ascontiguousarray(ds[var].values[:, mask].T)


def compute_agreement(
    chirps_dir: Path,
    era5_dir: Path,
    rainfall: xr.Dataset,
    aez_path: Path,
    cal: Calendars,
    crop: Crop,
    bucket: PlantingBucket,
    years: range,
) -> xr.Dataset:
    zone, lat, lon = read_zones(aez_path)
    mask = zone >= 0
    pixel_group = np.array([cal.group_of(ZONE_ORDER[z]) for z in zone[mask]])
    onsets = rainfall["ONSET"].values.reshape(len(years), -1)[:, mask.ravel()].T  # (pixels, years)
    n_pix = int(mask.sum())

    with xr.open_dataset(era5_dir / f"era5_precip_{years[0]}.nc", engine="h5netcdf") as ds:
        e_lat, e_lon = ds.lat.values, ds.lon.values
    grid_lat, grid_lon = np.meshgrid(lat, lon, indexing="ij")
    ilat = nearest_index(e_lat, grid_lat[mask])
    ilon = nearest_index(e_lon, grid_lon[mask])

    def era5_series(year: int) -> npt.NDArray[np.float32]:
        with xr.open_dataset(era5_dir / f"era5_precip_{year}.nc", engine="h5netcdf") as ds:
            return np.ascontiguousarray(ds["precip"].values[:, ilat, ilon].T)

    chirps_tot = np.full((n_pix, len(years)), np.nan)
    era5_tot = np.full((n_pix, len(years)), np.nan)
    for yi, year in enumerate(years):
        c_parts = [_pixels(chirps_dir / f"chirps_v2.0_{year}.nc", mask, "precip")]
        e_parts = [era5_series(year)]
        if (chirps_dir / f"chirps_v2.0_{year + 1}.nc").exists() and (
            era5_dir / f"era5_precip_{year + 1}.nc"
        ).exists():
            c_parts.append(_pixels(chirps_dir / f"chirps_v2.0_{year + 1}.nc", mask, "precip"))
            e_parts.append(era5_series(year + 1))
        c_series, e_series = np.concatenate(c_parts, axis=1), np.concatenate(e_parts, axis=1)
        for group in ZoneGroup:
            pix = pixel_group == group
            if not pix.any() or bucket not in cal.crops[crop].groups[group].buckets:
                continue
            gcal = cal.crops[crop].groups[group]
            length = gcal.buckets[bucket].days or gcal.days
            start = window_starts(year, cal, crop, bucket, group, onsets[pix, yi])
            chirps_tot[pix, yi] = window_totals(c_series[pix], start, length)
            era5_tot[pix, yi] = window_totals(e_series[pix], start, length)
        log.info("%d: seasonal totals done", year)

    r = seasonal_correlation(chirps_tot, era5_tot)
    with np.errstate(invalid="ignore", divide="ignore"):
        bias = np.nanmean(era5_tot, axis=1) / np.nanmean(chirps_tot, axis=1)

    def grid(flat: npt.NDArray[np.float64]) -> npt.NDArray[np.float32]:
        out = np.full(zone.shape, np.nan, dtype=np.float32)
        out[mask] = flat
        return out

    return xr.Dataset(
        {
            "SOURCE_AGREEMENT": (("lat", "lon"), grid(np.clip(r, 0.0, 1.0))),
            "CORRELATION_RAW": (("lat", "lon"), grid(r)),
            "ERA5_TO_CHIRPS_RATIO": (("lat", "lon"), grid(bias)),
        },
        coords={"lat": lat, "lon": lon},
        attrs={
            "crop": crop.value,
            "bucket": bucket.value,
            "years": f"{years[0]}-{years[-1]} ({len(years)} seasons)",
            "sources": "CHIRPS v2.0 daily; ERA5 single levels daily total precipitation (0.25 degrees)",
            "definition": "Pearson correlation of seasonal rainfall totals over the same growing windows, "
            "limited to 0 to 1 (methodology §10, R20)",
        },
    )


def run(
    chirps_dir: Path,
    era5_dir: Path,
    rainfall_path: Path,
    aez_path: Path,
    out_dir: Path,
    cal: Calendars,
    crop: Crop,
    bucket: PlantingBucket,
    years: range,
) -> Path:
    with xr.open_dataset(rainfall_path, engine="h5netcdf") as rainfall:
        if rainfall.sizes["year"] != len(years):
            raise ValueError(
                f"rainfall run has {rainfall.sizes['year']} seasons, asked for {len(years)}"
            )
        ds = compute_agreement(
            chirps_dir, era5_dir, rainfall.load(), aez_path, cal, crop, bucket, years
        )
    out_dir.mkdir(parents=True, exist_ok=True)
    nc = out_dir / f"{crop.value}_{bucket.value}_{len(years)}y_agreement.nc"
    ds.to_netcdf(nc, engine="h5netcdf")
    r = ds["CORRELATION_RAW"].values
    r = r[np.isfinite(r)]
    log.info(
        "agreement: %d pixels, median r %.2f, share below 0.3: %.1f%%",
        r.size,
        float(np.median(r)),
        100 * float((r < 0.3).mean()),
    )
    return nc


__all__ = ["compute_agreement", "run", "seasonal_correlation", "window_totals"]
