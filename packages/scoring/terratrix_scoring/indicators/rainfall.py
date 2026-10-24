"""Rainfall indicators from daily CHIRPS (TRD §17.2 stage 4, Appendix B).

Inputs are daily rainfall in mm. Per-season functions take the crop's growing
window along the last axis, shape (..., days), and return one value per series.
`rainfall_indicators` takes (..., seasons, days) and aggregates over seasons.

Missing data rule: a season with any missing day gives NaN for that season;
aggregates over seasons ignore NaN seasons (completeness feeds confidence).
"""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import numpy.typing as npt
from numpy.lib.stride_tricks import sliding_window_view
from scipy.special import gammainc, ndtri

from terratrix_scoring.indicators._arrays import (
    FloatArray,
    as_float,
    complete,
    count_runs,
    longest_run,
    nanmean,
    nanpercentile,
    run_lengths,
)
from terratrix_scoring.indicators.trend import trend

DRY_DAY_MM = 1.0  # a day with less than 1 mm is dry
DRY_SPELL_DAYS = 7
DROUGHT_SPI = -1.0
RX_DAYS = 5
RX_PERCENTILE = 90.0

# SPI needs enough wet seasons to fit a gamma distribution.
SPI_MIN_POSITIVE = 10
# SPI is bounded as in common practice (|SPI| <= 3.09, i.e. 1-in-1000).
SPI_LIMIT = 3.09


def seasonal_total(precip: npt.ArrayLike) -> FloatArray:
    """RAIN_SEASON for one season: total rainfall over the window (mm)."""
    return np.asarray(as_float(precip).sum(axis=-1), dtype=np.float64)


def max_dry_run(precip: npt.ArrayLike, *, dry_mm: float = DRY_DAY_MM) -> FloatArray:
    """CDD for one season: longest run of consecutive dry days."""
    p = as_float(precip)
    return np.where(complete(p), longest_run(p < dry_mm), np.nan)


def dry_spell_count(
    precip: npt.ArrayLike, *, min_days: int = DRY_SPELL_DAYS, dry_mm: float = DRY_DAY_MM
) -> FloatArray:
    """DRY_SPELLS for one season: runs of at least `min_days` dry days."""
    p = as_float(precip)
    return np.where(complete(p), count_runs(p < dry_mm, min_days), np.nan)


def max_n_day_total(precip: npt.ArrayLike, *, days: int = RX_DAYS) -> FloatArray:
    """Rx5day for one season: the wettest `days`-day total in the window (mm)."""
    p = as_float(precip)
    if p.shape[-1] < days:
        raise ValueError(f"window has {p.shape[-1]} days, need at least {days}")
    sums = sliding_window_view(p, days, axis=-1).sum(axis=-1)
    return np.asarray(sums.max(axis=-1), dtype=np.float64)  # NaN propagates


def spi(totals: npt.ArrayLike) -> FloatArray:
    """Standardized Precipitation Index of each season's total (McKee et al. 1993).

    `totals` has one value per season along the last axis; the gamma distribution
    is fitted on those same seasons (the historical baseline window).

    - Gamma shape and scale by Thom's (1958) maximum-likelihood approximation,
      fitted on the seasons with rain.
    - Seasons with no rain are handled by the mixed distribution
      H(x) = q + (1 - q) G(x), q = share of dry seasons.
    - SPI = inverse standard normal of H(x), limited to +/-3.09.

    Returns NaN for every season of a series with fewer than SPI_MIN_POSITIVE
    wet seasons, or with no spread to fit.
    """
    x = as_float(totals)
    valid = ~np.isnan(x)
    wet = valid & (x > 0)
    n_valid = valid.sum(axis=-1)
    n_wet = wet.sum(axis=-1)

    with np.errstate(divide="ignore", invalid="ignore"):
        mean = np.where(wet, x, 0.0).sum(axis=-1) / n_wet
        mean_log = np.where(wet, np.log(np.where(wet, x, 1.0)), 0.0).sum(axis=-1) / n_wet
        a = np.log(mean) - mean_log
        shape = (1.0 + np.sqrt(1.0 + 4.0 * a / 3.0)) / (4.0 * a)
        scale = mean / shape
        q = (n_valid - n_wet) / n_valid

        g = gammainc(shape[..., None], np.where(wet, x, 0.0) / scale[..., None])
        h = q[..., None] + (1.0 - q[..., None]) * np.where(wet, g, 0.0)
        z = np.clip(ndtri(h), -SPI_LIMIT, SPI_LIMIT)

    # Check spread on the values themselves: for identical totals, rounding can leave a
    # tiny positive A and a meaningless fit.
    spread = np.where(wet, x, -np.inf).max(axis=-1) > np.where(wet, x, np.inf).min(axis=-1)
    fit_ok = (n_wet >= SPI_MIN_POSITIVE) & spread & (a > 0) & np.isfinite(a)
    return np.asarray(np.where(valid & fit_ok[..., None], z, np.nan), dtype=np.float64)


def spi_pooled(totals: npt.ArrayLike) -> FloatArray:
    """SPI with a single gamma fit on every value given (all pixels and seasons).

    Passed every cropland pixel of a run, this is the national baseline used for
    DRT_FREQ (decision R16): a drought season is one that is dry by national
    standards for that crop and window, not by the pixel's own normal, which made
    about 16% of seasons "drought" everywhere.
    """
    x = as_float(totals)
    return np.asarray(spi(x.reshape(1, -1)).reshape(x.shape), dtype=np.float64)


def share_at_or_below(values: npt.ArrayLike, threshold: float) -> FloatArray:
    """Share of non-NaN seasons with value <= threshold (DRT_FREQ when applied to SPI)."""
    v = as_float(values)
    valid = ~np.isnan(v)
    n = valid.sum(axis=-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        share = (valid & (v <= threshold)).sum(axis=-1) / n
    return np.asarray(np.where(n > 0, share, np.nan), dtype=np.float64)


def onset_day(
    precip: npt.ArrayLike,
    *,
    search_days: int,
    rain_mm: float = 20.0,
    rain_days: int = 3,
    lookahead_days: int = 30,
    max_dry_days: int = 10,
    dry_mm: float = DRY_DAY_MM,
) -> FloatArray:
    """Rainy-season onset (Appendix B): days after the search start, or NaN if none.

    Day d is the onset when rain over days d .. d+2 totals at least 20 mm and the
    30 days after that 3-day period contain no dry spell of 10 days or more.
    `precip` starts on the search start date (1 March south, 1 May north) and
    must cover `search_days + rain_days + lookahead_days - 1` days so every
    candidate day has a full look-ahead.
    """
    p = as_float(precip)
    need = search_days + rain_days + lookahead_days - 1
    if p.shape[-1] < need:
        raise ValueError(f"series has {p.shape[-1]} days, onset search needs {need}")
    p = p[..., :need]

    rain = sliding_window_view(p, rain_days, axis=-1)[..., :search_days, :].sum(axis=-1)

    # A look-ahead window [a, a + L) contains a dry spell of k days exactly when some day j
    # in [a + k - 1, a + L - 1] ends a dry run of at least k days. Counting those days with
    # a cumulative sum avoids materializing one window per candidate day.
    k = max_dry_days
    spell_end = run_lengths(p < dry_mm) >= k
    csum = np.concatenate(
        [np.zeros((*p.shape[:-1], 1), dtype=np.int64), np.cumsum(spell_end, axis=-1)], axis=-1
    )
    first_day = np.arange(search_days) + rain_days  # look-ahead start for each candidate
    lo = first_day + k - 1
    hi = first_day + lookahead_days  # exclusive
    spells = np.where(lo < hi, csum[..., np.minimum(hi, need)] - csum[..., np.minimum(lo, hi)], 0)
    ok = (rain >= rain_mm) & (spells == 0)

    first = ok.argmax(axis=-1).astype(np.float64)
    return np.asarray(np.where(ok.any(axis=-1) & complete(p), first, np.nan), dtype=np.float64)


def onset_sd(onsets: npt.ArrayLike) -> FloatArray:
    """ONSET_SD: standard deviation (days) of onset across seasons.

    Seasons where the rains never started (NaN) are left out; needs two or more onsets.
    """
    o = as_float(onsets)
    n = (~np.isnan(o)).sum(axis=-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        mean = np.nansum(o, axis=-1) / n
        sd = np.sqrt(np.nansum((o - mean[..., None]) ** 2, axis=-1) / (n - 1))
    return np.asarray(np.where(n >= 2, sd, np.nan), dtype=np.float64)


def season_values(precip: npt.ArrayLike) -> dict[str, FloatArray]:
    """Per-season values for one growing window, (..., days) -> (...).

    Keys: total, max_dry_run, dry_spells, max_5day. A season with any missing day is NaN.
    """
    p = as_float(precip)
    full = complete(p)
    return {
        "total": np.where(full, seasonal_total(p), np.nan),
        "max_dry_run": max_dry_run(p),
        "dry_spells": dry_spell_count(p),
        "max_5day": np.where(full, max_n_day_total(p), np.nan),
    }


def aggregate_rainfall(
    seasons: Mapping[str, npt.ArrayLike], onsets: npt.ArrayLike | None = None
) -> tuple[dict[str, FloatArray], dict[str, FloatArray]]:
    """Indicators over a historical window from per-season values, (..., seasons) -> (...).

    `seasons` holds the `season_values` keys stacked along the last axis, oldest first.
    DRT_FREQ uses one SPI baseline fitted on all the series given together, so pass the
    whole national population of pixels in one call.
    `onsets` is (..., seasons) from `onset_day`, when onset is computed.
    Returns (values by indicator code, trend p-values by indicator code).
    """
    totals = as_float(seasons["total"])
    rain_trend = trend(totals)
    values: dict[str, FloatArray] = {
        "RAIN_SEASON": nanmean(totals),
        "DRT_FREQ": share_at_or_below(spi_pooled(totals), DROUGHT_SPI),
        "CDD_MAX": nanmean(as_float(seasons["max_dry_run"])),
        "DRY_SPELLS": nanmean(as_float(seasons["dry_spells"])),
        "RAIN_TREND": rain_trend.slope,
        "RX5DAY": nanpercentile(as_float(seasons["max_5day"]), RX_PERCENTILE),
    }
    if onsets is not None:
        values["ONSET_SD"] = onset_sd(onsets)
    return values, {"RAIN_TREND": rain_trend.p_value}


def rainfall_indicators(
    precip: npt.ArrayLike, onsets: npt.ArrayLike | None = None
) -> tuple[dict[str, FloatArray], dict[str, FloatArray]]:
    """All rainfall-based indicators for a historical window.

    `precip` is (..., seasons, days): each season's growing window, oldest first.
    `onsets` is (..., seasons) from `onset_day`, when the zone uses computed onset.
    Returns (values by indicator code, trend p-values by indicator code).
    """
    return aggregate_rainfall(season_values(precip), onsets)
