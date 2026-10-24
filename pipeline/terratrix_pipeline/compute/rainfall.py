"""Rainfall indicators for every CHIRPS pixel, one crop and planting bucket (ARCHITECTURE §8.5).

For each year the growing window is placed per pixel: the zone's calendar gives the
nominal bucket date, and that year's computed onset moves it (methodology §4.4).
Per-season values are kept per year, so only one or two years of daily data are in
memory at a time; the indicators are then aggregated over the historical window.
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path

import numpy as np
import numpy.typing as npt
import xarray as xr

from terratrix_pipeline.compute.review import Panel, write_review
from terratrix_pipeline.prepare.aez import read_zones
from terratrix_scoring import Calendars, Crop, PlantingBucket
from terratrix_scoring.aez import ZONE_ORDER
from terratrix_scoring.calendars import ZoneGroup
from terratrix_scoring.indicators import aggregate_rainfall, onset_day, season_values

log = logging.getLogger(__name__)

SEASON_KEYS = ("total", "max_dry_run", "dry_spells", "max_5day")


def _day_index(year: int, month_day: str) -> int:
    month, day = (int(x) for x in month_day.split("-"))
    return (date(year, month, day) - date(year, 1, 1)).days


def _load_pixels(path: Path, mask: npt.NDArray[np.bool_]) -> npt.NDArray[np.float32]:
    """Daily rainfall of the masked pixels, shape (pixels, days)."""
    with xr.open_dataset(path, engine="h5netcdf") as ds:
        return np.ascontiguousarray(ds["precip"].values[:, mask].T)


def window_starts(
    year: int,
    cal: Calendars,
    crop: Crop,
    bucket: PlantingBucket,
    group: ZoneGroup,
    onset: npt.NDArray[np.float64],
) -> npt.NDArray[np.int64]:
    """Planting day (index from 1 Jan of `year`) per pixel, moved by that year's onset.

    `onset` is days after the zone group's onset search start, NaN where none was found
    (the nominal date is used). Matches `terratrix_scoring.season_window`.
    """
    gcal = cal.crops[crop].groups[group]
    start = np.full(onset.shape, _day_index(year, gcal.buckets[bucket].start), dtype=np.int64)
    if bucket is not PlantingBucket.SECOND:
        search_start = _day_index(year, cal.zone_groups[group].onset_search_start)
        main = _day_index(year, gcal.buckets[PlantingBucket.MAIN].start)
        limit = cal.max_onset_shift_days
        shift = np.clip(search_start + onset - main, -limit, limit)
        start += np.nan_to_num(shift, nan=0.0).astype(np.int64)
    return start


def place_windows(
    series: npt.NDArray[np.float32],
    year: int,
    cal: Calendars,
    crop: Crop,
    bucket: PlantingBucket,
    group: ZoneGroup,
) -> tuple[npt.NDArray[np.float32], npt.NDArray[np.float64]]:
    """Growing windows and onsets for one zone group and year.

    `series` is (pixels, days) starting 1 Jan of `year` and may run into the next year.
    Returns (windows (pixels, window days), onset (pixels,) in days after the search start).
    Days past the end of `series` are NaN.
    """
    gcal = cal.crops[crop].groups[group]
    spec = gcal.buckets[bucket]
    zone_spec = cal.zone_groups[group]
    rule = cal.onset

    search_start = _day_index(year, zone_spec.onset_search_start)
    need = zone_spec.onset_search_days + rule.rain_days + rule.lookahead_days - 1
    onset = onset_day(
        series[:, search_start : search_start + need],
        search_days=zone_spec.onset_search_days,
        rain_mm=rule.rain_mm,
        rain_days=rule.rain_days,
        lookahead_days=rule.lookahead_days,
        max_dry_days=rule.max_dry_days,
    )

    start = window_starts(year, cal, crop, bucket, group, onset)
    length = spec.days or gcal.days
    idx = start[:, None] + np.arange(length)
    inside = idx < series.shape[1]
    windows = np.take_along_axis(series, np.minimum(idx, series.shape[1] - 1), axis=1)
    return np.where(inside, windows, np.nan).astype(np.float32), onset


def compute_rainfall(
    chirps_dir: Path,
    aez_path: Path,
    cal: Calendars,
    crop: Crop,
    bucket: PlantingBucket,
    years: range,
) -> xr.Dataset:
    zone, lat, lon = read_zones(aez_path)
    mask = zone >= 0
    pixel_group = np.array([cal.group_of(ZONE_ORDER[z]) for z in zone[mask]])
    n_pix, n_years = int(mask.sum()), len(years)

    seasons = {k: np.full((n_pix, n_years), np.nan) for k in SEASON_KEYS}
    onsets = np.full((n_pix, n_years), np.nan)

    for yi, year in enumerate(years):
        current = chirps_dir / f"chirps_v2.0_{year}.nc"
        following = chirps_dir / f"chirps_v2.0_{year + 1}.nc"
        parts = [_load_pixels(current, mask)]
        if following.exists():
            parts.append(_load_pixels(following, mask))
        series = np.concatenate(parts, axis=1)

        for group in ZoneGroup:
            pix = pixel_group == group
            if not pix.any() or bucket not in cal.crops[crop].groups[group].buckets:
                continue
            windows, onset = place_windows(series[pix], year, cal, crop, bucket, group)
            for key, value in season_values(windows).items():
                seasons[key][pix, yi] = value
            onsets[pix, yi] = onset
        log.info("%d: seasons placed for %d pixels", year, n_pix)

    values, pvals = aggregate_rainfall(seasons, onsets)
    onset_found = (~np.isnan(onsets)).mean(axis=1)

    def grid(flat: npt.NDArray[np.float64]) -> npt.NDArray[np.float32]:
        out = np.full(mask.shape, np.nan, dtype=np.float32)
        out[mask] = flat
        return out

    data: dict[str, tuple[tuple[str, ...], npt.NDArray[np.float32]]] = {
        code: (("lat", "lon"), grid(v)) for code, v in values.items()
    }
    data["RAIN_TREND_P"] = (("lat", "lon"), grid(pvals["RAIN_TREND"]))
    data["ONSET_FOUND_SHARE"] = (("lat", "lon"), grid(onset_found))
    # Per-year onset (days after the zone group's search start), reused by the heat stage
    # so its windows move with the same onsets.
    onset_grid = np.full((n_years, *mask.shape), np.nan, dtype=np.float32)
    onset_grid[:, mask] = onsets.T
    data["ONSET"] = (("year", "lat", "lon"), onset_grid)
    return xr.Dataset(
        data,
        coords={"year": np.array(list(years)), "lat": lat, "lon": lon},
        attrs={
            "crop": crop.value,
            "bucket": bucket.value,
            "years": f"{years[0]}-{years[-1]} ({n_years} seasons)",
            "calendar_version": cal.calendar_version,
            "source": "CHIRPS v2.0 daily",
        },
    )


MAP_PANELS: tuple[Panel, ...] = (
    ("RAIN_SEASON", "Season rainfall (mm)", "YlGnBu"),
    ("DRT_FREQ", "Drought season frequency (SPI ≤ -1)", "YlOrBr"),
    ("CDD_MAX", "Longest dry run (days)", "YlOrBr"),
    ("DRY_SPELLS", "Dry spells ≥ 7 days per season", "YlOrBr"),
    ("ONSET_SD", "Onset variability (days, SD)", "YlOrBr"),
    ("RAIN_TREND", "Rainfall trend (mm per season)", "BrBG"),
    ("RX5DAY", "Wettest 5 days, 90th pct (mm)", "PuBu"),
    ("ONSET_FOUND_SHARE", "Share of seasons with an onset", "Greens"),
)


def zone_group_names(zone: npt.NDArray[np.int8], cal: Calendars) -> npt.NDArray[np.object_]:
    """Zone group name per grid cell ("" where no zone)."""
    names = np.full(zone.shape, "", dtype=object)
    for idx, z in enumerate(ZONE_ORDER):
        names[zone == idx] = cal.group_of(z).value
    return names


def run(
    chirps_dir: Path,
    aez_path: Path,
    out_dir: Path,
    cal: Calendars,
    crop: Crop,
    bucket: PlantingBucket,
    years: range,
    reference_csv: Path | None,
) -> Path:
    ds = compute_rainfall(chirps_dir, aez_path, cal, crop, bucket, years)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{crop.value}_{bucket.value}_{len(years)}y_rainfall"
    nc = out_dir / f"{stem}.nc"
    ds.to_netcdf(nc, engine="h5netcdf")
    zone, _, _ = read_zones(aez_path)
    title = f"{crop.value.title()} {bucket.value} bucket, rainfall indicators, CHIRPS {ds.attrs['years']}"
    write_review(ds, zone_group_names(zone, cal), MAP_PANELS, title, out_dir, stem, reference_csv)
    log.info("wrote %s", nc)
    return nc
