"""Review outputs for an indicator run (M0-D3): maps, distributions, plausibility summary."""

from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import xarray as xr

from terratrix_scoring.calendars import ZoneGroup

# (variable, title, colour map)
Panel = tuple[str, str, str]

GROUP_COLOURS = {
    ZoneGroup.SOUTH: "#1f5e3c",
    ZoneGroup.MIDDLE: "#7fb36a",
    ZoneGroup.NORTH: "#c8a46a",
}


def _pyplot() -> Any:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    return plt


def plot_maps(ds: xr.Dataset, panels: tuple[Panel, ...], title: str, path: Path) -> None:
    plt = _pyplot()
    rows = math.ceil(len(panels) / 4)
    fig, axes = plt.subplots(rows, 4, figsize=(16, 3.8 * rows), dpi=120, squeeze=False)
    for ax in axes.flat[len(panels) :]:
        ax.set_visible(False)
    for ax, (code, panel_title, cmap) in zip(axes.flat, panels, strict=False):
        values = ds[code]
        kwargs: dict[str, object] = {"cmap": cmap, "shading": "auto"}
        if np.isfinite(values).any():
            if code.endswith("_TREND"):  # diverging around zero
                limit = float(np.nanpercentile(np.abs(values), 98)) or 1.0
                kwargs.update(vmin=-limit, vmax=limit)
            else:
                lo, hi = np.nanpercentile(values, [2, 98])
                kwargs.update(vmin=float(lo), vmax=float(max(hi, lo + 1e-6)))
        mesh = ax.pcolormesh(ds.lon, ds.lat, values, **kwargs)
        ax.set_title(panel_title, fontsize=9)
        ax.set_aspect("equal")
        ax.tick_params(labelsize=7)
        fig.colorbar(mesh, ax=ax, shrink=0.75).ax.tick_params(labelsize=7)
    fig.suptitle(title, fontsize=11)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def plot_distributions(
    ds: xr.Dataset, groups: npt.NDArray[np.object_], panels: tuple[Panel, ...], path: Path
) -> None:
    plt = _pyplot()
    rows = math.ceil(len(panels) / 4)
    fig, axes = plt.subplots(rows, 4, figsize=(16, 3.5 * rows), dpi=120, squeeze=False)
    for ax in axes.flat[len(panels) :]:
        ax.set_visible(False)
    for ax, (code, title, _) in zip(axes.flat, panels, strict=False):
        values = ds[code].values
        finite = values[np.isfinite(values)]
        ax.set_title(title, fontsize=9)
        ax.tick_params(labelsize=7)
        if finite.size == 0:
            ax.text(0.5, 0.5, "no data", ha="center", va="center", transform=ax.transAxes)
            continue
        lo, hi = np.percentile(finite, 0.5), np.percentile(finite, 99.5)
        bins = np.linspace(lo, hi, 40) if hi > lo else 10
        for group, colour in GROUP_COLOURS.items():
            sel = values[(groups == group.value) & np.isfinite(values)]
            ax.hist(sel, bins=bins, alpha=0.6, color=colour, label=group.value.title())
    axes.flat[0].legend(fontsize=8)
    fig.suptitle(
        "Distribution by zone group (all land pixels; cropland mask not applied yet)", fontsize=11
    )
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def summary(
    ds: xr.Dataset,
    groups: npt.NDArray[np.object_],
    panels: tuple[Panel, ...],
    reference_csv: Path | None,
) -> str:
    codes = [c for c, _, _ in panels]
    lines = [
        f"{ds.attrs['crop']} {ds.attrs['bucket']}, {ds.attrs['years']}",
        "",
        "Median by zone group:",
        "  " + f"{'group':8s}" + "".join(f"{c:>18s}" for c in codes),
    ]
    for group in ZoneGroup:
        sel = groups == group.value
        meds = [
            float(np.nanmedian(ds[c].values[sel]))
            if np.isfinite(ds[c].values[sel]).any()
            else math.nan
            for c in codes
        ]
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


def write_review(
    ds: xr.Dataset,
    groups: npt.NDArray[np.object_],
    panels: tuple[Panel, ...],
    title: str,
    out_dir: Path,
    stem: str,
    reference_csv: Path | None,
) -> None:
    plot_maps(ds, panels, title, out_dir / f"{stem}_maps.png")
    plot_distributions(ds, groups, panels, out_dir / f"{stem}_distributions.png")
    text = summary(ds, groups, panels, reference_csv)
    (out_dir / f"{stem}_summary.txt").write_text(text + "\n", encoding="utf-8")
