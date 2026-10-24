"""Heat indicators from daily maximum temperature (ERA5-Land, TRD §17.2 stage 4).

Inputs are daily Tmax in °C over the crop's sensitive stage (e.g. maize
flowering, about 55 to 75 days after planting), shape (..., seasons, days).
The crop's Tmax threshold comes from the crop calendar (Appendix B).
"""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from terratrix_scoring.indicators._arrays import FloatArray, as_float, complete, nanmean
from terratrix_scoring.indicators.trend import trend

# A season with at least this many hot days counts towards HEAT_FREQ.
HOT_SEASON_DAYS = 5


def hot_days(tmax: npt.ArrayLike, threshold_c: float) -> FloatArray:
    """Days in the window with Tmax strictly above the crop threshold."""
    t = as_float(tmax)
    return np.where(complete(t), (t > threshold_c).sum(axis=-1), np.nan)


def share_at_or_above(values: npt.ArrayLike, threshold: float) -> FloatArray:
    v = as_float(values)
    valid = ~np.isnan(v)
    n = valid.sum(axis=-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        share = (valid & (v >= threshold)).sum(axis=-1) / n
    return np.asarray(np.where(n > 0, share, np.nan), dtype=np.float64)


def heat_indicators(
    tmax: npt.ArrayLike, threshold_c: float
) -> tuple[dict[str, FloatArray], dict[str, FloatArray]]:
    """HEAT_DAYS, HEAT_FREQ and HEAT_TREND for a historical window.

    Returns (values by indicator code, trend p-values by indicator code).
    """
    return aggregate_heat(hot_days(tmax, threshold_c))


def aggregate_heat(
    hot_days_per_season: npt.ArrayLike,
) -> tuple[dict[str, FloatArray], dict[str, FloatArray]]:
    """Heat indicators from per-season hot-day counts, (..., seasons) -> (...)."""
    days = as_float(hot_days_per_season)
    heat_trend = trend(days)
    values: dict[str, FloatArray] = {
        "HEAT_DAYS": nanmean(days),
        "HEAT_FREQ": share_at_or_above(days, HOT_SEASON_DAYS),
        "HEAT_TREND": heat_trend.slope,
    }
    return values, {"HEAT_TREND": heat_trend.p_value}
