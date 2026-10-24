"""Agro-ecological zone map from CHIRPS rainfall (methodology §4.1, R15).

Builds the mean daily rainfall for each day of the year from the yearly CHIRPS
files, then applies `terratrix_scoring.aez` to get the growing period (LGP) and
zone of every pixel. Writes a NetCDF, a PNG map for review, and an agreement
report against the QA reference locations.
"""

from __future__ import annotations

import csv
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import xarray as xr

from terratrix_scoring import Calendars, Zone
from terratrix_scoring.aez import DAYS, ZONE_ORDER, growing_period_days, zone_index

log = logging.getLogger(__name__)


def doy_climatology(paths: Sequence[Path]) -> xr.DataArray:
    """Mean rainfall per day of year (365 days; 29 Feb is dropped), one year at a time."""
    total: np.ndarray | None = None
    count: np.ndarray | None = None
    coords: dict[str, np.ndarray] = {}
    for path in paths:
        with xr.open_dataset(path, engine="h5netcdf") as ds:
            p = ds["precip"]
            p = p.sel(time=~((p.time.dt.month == 2) & (p.time.dt.day == 29)))
            values = p.values.astype(np.float64)
            if values.shape[0] != DAYS:
                raise ValueError(f"{path.name}: expected {DAYS} days after dropping 29 Feb")
            if total is None:
                total = np.zeros_like(values)
                count = np.zeros_like(values)
                coords = {"lat": ds.lat.values, "lon": ds.lon.values}
            elif not (
                np.allclose(ds.lat.values, coords["lat"])
                and np.allclose(ds.lon.values, coords["lon"])
            ):
                raise ValueError(f"{path.name}: grid differs from the first year")
            assert count is not None
            valid = ~np.isnan(values)
            total += np.where(valid, values, 0.0)
            count += valid
    if total is None or count is None:
        raise ValueError("no CHIRPS files given")
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = np.where(count > 0, total / count, np.nan)
    return xr.DataArray(
        mean,
        dims=("doy", "lat", "lon"),
        coords={"doy": np.arange(1, DAYS + 1), **coords},
        name="precip_mean",
        attrs={"units": "mm/day", "years": len(paths)},
    )


def build_aez(paths: Sequence[Path], cal: Calendars) -> xr.Dataset:
    clim = doy_climatology(paths)
    rule = cal.aez_rule
    # Days on the last axis for the scoring functions.
    lgp = growing_period_days(np.moveaxis(clim.values, 0, -1), rule)
    zone = zone_index(lgp, rule)
    years = sorted(int(p.stem.rsplit("_", 1)[-1]) for p in paths)
    return xr.Dataset(
        {
            "lgp": (("lat", "lon"), lgp.astype(np.float32), {"units": "days"}),
            "zone": (
                ("lat", "lon"),
                zone,
                {
                    # -1 is a flag, not `missing_value`: that attribute would make readers
                    # decode the zone codes to floats with NaN.
                    "flag_values": [-1, *range(len(ZONE_ORDER))],
                    "flag_meanings": " ".join(["NO_DATA", *(z.value for z in ZONE_ORDER)]),
                },
            ),
        },
        coords={"lat": clim.lat.values, "lon": clim.lon.values},
        attrs={
            "calendar_version": cal.calendar_version,
            "method": rule.method,
            "chirps_years": f"{years[0]}-{years[-1]} ({len(years)} years)",
        },
    )


@dataclass(frozen=True)
class ReferenceCheck:
    name: str
    expected: Zone
    got: Zone | None
    lgp: float

    def steps_off(self) -> int | None:
        if self.got is None:
            return None
        return abs(ZONE_ORDER.index(self.got) - ZONE_ORDER.index(self.expected))


def read_zones(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Zone codes (int8, -1 = no data), latitudes and longitudes of an AEZ file."""
    with xr.open_dataset(path, engine="h5netcdf") as ds:
        zone = np.nan_to_num(ds["zone"].values, nan=-1).astype(np.int8)
        return zone, ds.lat.values, ds.lon.values


def check_reference(aez: xr.Dataset, reference_csv: Path) -> list[ReferenceCheck]:
    checks = []
    with reference_csv.open(encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            px = aez.sel(lat=float(row["latitude"]), lon=float(row["longitude"]), method="nearest")
            idx = int(px.zone)
            checks.append(
                ReferenceCheck(
                    name=row["name"],
                    expected=Zone(row["expected_zone"]),
                    got=ZONE_ORDER[idx] if idx >= 0 else None,
                    lgp=float(px.lgp),
                )
            )
    return checks


def summarize(checks: list[ReferenceCheck], cal: Calendars) -> str:
    n = len(checks)
    exact = sum(c.got == c.expected for c in checks)
    near = sum((c.steps_off() or 0) <= 1 and c.got is not None for c in checks)
    group = sum(
        c.got is not None and cal.group_of(c.got) == cal.group_of(c.expected) for c in checks
    )
    lines = [
        f"Reference zones: exact {exact}/{n}, within one zone {near}/{n}, "
        f"same calendar group {group}/{n}",
    ]
    for c in checks:
        if c.got != c.expected:
            got = c.got.value if c.got else "no data"
            lines.append(f"  {c.name}: LGP {c.lgp:.0f} -> {got} (expected {c.expected.value})")
    return "\n".join(lines)


COLOURS = ("#c8a46a", "#e0c97a", "#b9cf7e", "#7fb36a", "#4f8f58", "#1f5e3c")  # dry to wet


def plot(aez: xr.Dataset, path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import BoundaryNorm, ListedColormap
    from matplotlib.patches import Patch

    zone = aez["zone"].where(aez["zone"] >= 0)
    fig, ax = plt.subplots(figsize=(7.5, 6.5), dpi=150)
    cmap = ListedColormap(COLOURS)
    ax.pcolormesh(
        aez.lon,
        aez.lat,
        zone,
        cmap=cmap,
        norm=BoundaryNorm(np.arange(-0.5, 6.5), cmap.N),
        shading="auto",
    )
    ax.set_aspect("equal")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_title(
        f"Agro-ecological zones from rainfall LGP, CHIRPS {aez.attrs['chirps_years']}", fontsize=10
    )
    labels = [z.value.replace("_", " ").title() for z in ZONE_ORDER]
    ax.legend(
        handles=[Patch(color=c, label=label) for c, label in zip(COLOURS, labels, strict=True)][
            ::-1
        ],
        loc="lower right",
        fontsize=7,
        frameon=True,
    )
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)


def run(chirps_dir: Path, out_dir: Path, cal: Calendars, reference_csv: Path | None) -> Path:
    paths = sorted(chirps_dir.glob("chirps_v2.0_*.nc"))
    log.info("building AEZ from %d CHIRPS years", len(paths))
    aez = build_aez(paths, cal)
    out_dir.mkdir(parents=True, exist_ok=True)
    nc = out_dir / f"aez_v{cal.calendar_version}.nc"
    aez.to_netcdf(nc, engine="h5netcdf")
    plot(aez, out_dir / f"aez_v{cal.calendar_version}.png")
    if reference_csv is not None:
        report = summarize(check_reference(aez, reference_csv), cal)
        (out_dir / f"aez_v{cal.calendar_version}_reference.txt").write_text(
            report + "\n", encoding="utf-8"
        )
        log.info("%s", report)
    return nc
