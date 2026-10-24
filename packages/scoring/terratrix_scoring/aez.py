"""Agro-ecological zones from the length of the growing period (LGP).

Nigerian AEZs follow LGP bands (Sahel <= 90 days ... humid forest > 270 days).
v1.0 estimates LGP from rainfall alone: a day of the average year is a growing day
when its smoothed mean rainfall is at least `growing_day_mm` (half of a reference
evapotranspiration of 5 mm/day, as in the FAO definition P >= 0.5 PET). Days of
stored soil water after the rains (`carryover_days`) are added. This is a
provisional stand-in until ERA5-Land temperature gives a real PET (methodology R15).
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from terratrix_scoring.calendars import ZONES_DRY_TO_WET, AezRule, Zone

DAYS = 365

# Index order of the zone codes written by `zone_index` (driest to wettest).
ZONE_ORDER: tuple[Zone, ...] = ZONES_DRY_TO_WET


def circular_mean(values: npt.ArrayLike, window: int) -> npt.NDArray[np.float64]:
    """Running mean over the last axis (days of the year), wrapping round the year end."""
    v = np.asarray(values, dtype=np.float64)
    if window < 1 or window % 2 == 0:
        raise ValueError("window must be a positive odd number of days")
    half = window // 2
    padded = np.concatenate([v[..., -half:], v, v[..., :half]], axis=-1) if half else v
    csum = np.cumsum(padded, axis=-1)
    csum = np.concatenate([np.zeros((*csum.shape[:-1], 1)), csum], axis=-1)
    return np.asarray((csum[..., window:] - csum[..., :-window]) / window, dtype=np.float64)


def growing_period_days(climatology: npt.ArrayLike, rule: AezRule) -> npt.NDArray[np.float64]:
    """LGP in days from mean daily rainfall by day of year, shape (..., 365).

    NaN (no rainfall data, e.g. sea) gives NaN.
    """
    clim = np.asarray(climatology, dtype=np.float64)
    if clim.shape[-1] != DAYS:
        raise ValueError(f"climatology must have {DAYS} days on the last axis")
    smooth = circular_mean(clim, rule.smoothing_days)
    growing = (smooth >= rule.growing_day_mm).sum(axis=-1)
    lgp = np.minimum(DAYS, growing + np.where(growing > 0, rule.carryover_days, 0))
    return np.where(np.isnan(clim).any(axis=-1), np.nan, lgp.astype(np.float64))


def zone_index(lgp: npt.ArrayLike, rule: AezRule) -> npt.NDArray[np.int8]:
    """Index into ZONE_ORDER for each LGP; -1 where LGP is NaN."""
    days = np.asarray(lgp, dtype=np.float64)
    mins = np.array([rule.lgp_min_days[z] for z in ZONE_ORDER], dtype=np.float64)
    idx = np.searchsorted(mins, np.nan_to_num(days, nan=-1.0), side="right") - 1
    return np.where(np.isnan(days), -1, idx).astype(np.int8)
