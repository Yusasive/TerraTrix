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

    start = np.full(series.shape[0], _day_index(year, spec.start), dtype=np.int64)
    if bucket is not PlantingBucket.SECOND:
        main = _day_index(year, gcal.buckets[PlantingBucket.MAIN].start)
        shift = np.clip(
            search_start + onset - main, -cal.max_onset_shift_days, cal.max_onset_shift_days
        )
        start += np.nan_to_num(shift, nan=0.0).astype(np.int64)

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
    with xr.open_dataset(aez_path, engine="h5netcdf") as aez:
        zone = aez["zone"].values
        lat, lon = aez.lat.values, aez.lon.values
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

    data = {code: (("lat", "lon"), grid(v)) for code, v in values.items()}
    data["RAIN_TREND_P"] = (("lat", "lon"), grid(pvals["RAIN_TREND"]))
    data["ONSET_FOUND_SHARE"] = (("lat", "lon"), grid(onset_found))
    return xr.Dataset(
        data,
        coords={"lat": lat, "lon": lon},
        attrs={
            "crop": crop.value,
            "bucket": bucket.value,
            "years": f"{years[0]}-{years[-1]} ({n_years} seasons)",
            "calendar_version": cal.calendar_version,
            "source": "CHIRPS v2.0 daily",
        },
    )


# --- review outputs (M0-D3: maps, distributions, plausibility) --------------------------

MAP_PANELS = (
    ("RAIN_SEASON", "Season rainfall (mm)", "YlGnBu"),
    ("DRT_FREQ", "Drought season frequency (SPI ≤ -1)", "YlOrBr"),
    ("CDD_MAX", "Longest dry run (days)", "YlOrBr"),
    ("DRY_SPELLS", "Dry spells ≥ 7 days per season", "YlOrBr"),
    ("ONSET_SD", "Onset variability (days, SD)", "YlOrBr"),
    ("RAIN_TREND", "Rainfall trend (mm per season)", "BrBG"),
    ("RX5DAY", "Wettest 5 days, 90th pct (mm)", "PuBu"),
    ("ONSET_FOUND_SHARE", "Share of seasons with an onset", "Greens"),
)


def plot_maps(ds: xr.Dataset, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 4, figsize=(16, 7.5), dpi=120)
    for ax, (code, title, cmap) in zip(axes.flat, MAP_PANELS, strict=True):
        values = ds[code]
        kwargs: dict[str, object] = {"cmap": cmap, "shading": "auto"}
        if code == "RAIN_TREND":
            limit = float(np.nanpercentile(np.abs(values), 98))
            kwargs.update(vmin=-limit, vmax=limit)
        else:
            kwargs.update(
                vmin=float(np.nanpercentile(values, 2)), vmax=float(np.nanpercentile(values, 98))
            )
        mesh = ax.pcolormesh(ds.lon, ds.lat, values, **kwargs)
        ax.set_title(title, fontsize=9)
        ax.set_aspect("equal")
        ax.tick_params(labelsize=7)
        fig.colorbar(mesh, ax=ax, shrink=0.75).ax.tick_params(labelsize=7)
    fig.suptitle(
        f"{ds.attrs['crop'].title()} {ds.attrs['bucket']} bucket, rainfall indicators, CHIRPS {ds.attrs['years']}",
        fontsize=11,
    )
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def plot_distributions(ds: xr.Dataset, groups: xr.DataArray, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 4, figsize=(16, 7), dpi=120)
    colours = {ZoneGroup.SOUTH: "#1f5e3c", ZoneGroup.MIDDLE: "#7fb36a", ZoneGroup.NORTH: "#c8a46a"}
    for ax, (code, title, _) in zip(axes.flat, MAP_PANELS, strict=True):
        values = ds[code].values
        finite = values[np.isfinite(values)]
        ax.set_title(title, fontsize=9)
        ax.tick_params(labelsize=7)
        if finite.size == 0:
            ax.text(0.5, 0.5, "no data", ha="center", va="center", transform=ax.transAxes)
            continue
        lo, hi = np.percentile(finite, 0.5), np.percentile(finite, 99.5)
        bins = np.linspace(lo, hi, 40) if hi > lo else 10
        for group, colour in colours.items():
            sel = values[(groups.values == group.value) & np.isfinite(values)]
            ax.hist(sel, bins=bins, alpha=0.6, color=colour, label=group.value.title())
    axes.flat[0].legend(fontsize=8)
    fig.suptitle(
        "Distribution by zone group (all land pixels; cropland mask not applied yet)", fontsize=11
    )
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def zone_groups_grid(aez_path: Path, cal: Calendars) -> xr.DataArray:
    with xr.open_dataset(aez_path, engine="h5netcdf") as aez:
        zone = aez["zone"].values
        lat, lon = aez.lat.values, aez.lon.values
    names = np.full(zone.shape, "", dtype=object)
    for idx, z in enumerate(ZONE_ORDER):
        names[zone == idx] = cal.group_of(z).value
    return xr.DataArray(names, dims=("lat", "lon"), coords={"lat": lat, "lon": lon})


def summary(ds: xr.Dataset, groups: xr.DataArray, reference_csv: Path | None) -> str:
    import csv

    codes = [c for c, _, _ in MAP_PANELS]
    lines = [
        f"{ds.attrs['crop']} {ds.attrs['bucket']}, {ds.attrs['years']}",
        "",
        "Median by zone group:",
    ]
    lines.append("  " + f"{'group':8s}" + "".join(f"{c:>18s}" for c in codes))
    for group in ZoneGroup:
        sel = groups.values == group.value
        meds = [float(np.nanmedian(ds[c].values[sel])) for c in codes]
        lines.append("  " + f"{group.value:8s}" + "".join(f"{m:18.2f}" for m in meds))
    if reference_csv is not None:
        lines += ["", "Reference locations:"]
        lines.append("  " + f"{'name':30s}" + "".join(f"{c:>18s}" for c in codes))
        with reference_csv.open(encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                px = ds.sel(
                    lat=float(row["latitude"]), lon=float(row["longitude"]), method="nearest"
                )
                lines.append(
                    "  "
                    + f"{row['name'][:30]:30s}"
                    + "".join(f"{float(px[c]):18.2f}" for c in codes)
                )
    return "\n".join(lines)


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
    groups = zone_groups_grid(aez_path, cal)
    plot_maps(ds, out_dir / f"{stem}_maps.png")
    plot_distributions(ds, groups, out_dir / f"{stem}_distributions.png")
    text = summary(ds, groups, reference_csv)
    (out_dir / f"{stem}_summary.txt").write_text(text + "\n", encoding="utf-8")
    log.info("wrote %s", nc)
    return nc
