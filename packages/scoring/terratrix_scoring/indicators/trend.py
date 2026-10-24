"""Trend indicators: Sen's slope with a Mann-Kendall significance test (TRD §17.2).

Used for RAIN_TREND (on seasonal rainfall totals) and HEAT_TREND (on heat days).
Series run along the last axis, one value per season, oldest first. Missing
seasons (NaN) are left out of every pair they take part in.
"""

from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt
from scipy.special import erfc

from terratrix_scoring.indicators._arrays import FloatArray, as_float

# Fewer seasons than this cannot give a meaningful trend; the result is NaN.
MIN_SEASONS = 4


@dataclass(frozen=True)
class Trend:
    slope: FloatArray
    """Sen's slope, in units of the series per season."""
    p_value: FloatArray
    """Two-sided Mann-Kendall p-value (normal approximation, tie-corrected)."""


def _pairs(n: int) -> tuple[npt.NDArray[np.intp], npt.NDArray[np.intp]]:
    i, j = np.triu_indices(n, k=1)
    return i, j


def sens_slope(series: npt.ArrayLike) -> FloatArray:
    """Median of the slopes between every pair of seasons (Sen 1968)."""
    y = as_float(series)
    n = y.shape[-1]
    i, j = _pairs(n)
    slopes = (y[..., j] - y[..., i]) / (j - i)
    valid = (~np.isnan(y)).sum(axis=-1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # all-NaN slices
        median = np.nanmedian(slopes, axis=-1)
    return np.asarray(np.where(valid >= MIN_SEASONS, median, np.nan), dtype=np.float64)


def mann_kendall_p(series: npt.ArrayLike) -> FloatArray:
    """Two-sided p-value of the Mann-Kendall test for a monotonic trend.

    S = sum of sign(y_j - y_i) over pairs i < j. Its variance uses the standard
    tie correction: (n(n-1)(2n+5) - sum over tie groups of t(t-1)(2t+5)) / 18,
    then Z = (S - sign(S)) / sqrt(var) (continuity correction).
    """
    y = as_float(series)
    n_total = y.shape[-1]
    i, j = _pairs(n_total)
    diff = y[..., j] - y[..., i]
    s = np.where(np.isnan(diff), 0.0, np.sign(diff)).sum(axis=-1)

    valid = ~np.isnan(y)
    n = valid.sum(axis=-1)
    # For a tie group of size t, each member has c = t equal values (itself included),
    # so summing (c - 1)(2c + 5) over members gives t(t - 1)(2t + 5) per group.
    c = (y[..., :, None] == y[..., None, :]).sum(axis=-1)
    ties = np.where(valid, (c - 1) * (2 * c + 5), 0).sum(axis=-1)
    var = (n * (n - 1) * (2 * n + 5) - ties) / 18.0

    with np.errstate(divide="ignore", invalid="ignore"):
        z = np.where(s > 0, (s - 1) / np.sqrt(var), np.where(s < 0, (s + 1) / np.sqrt(var), 0.0))
    p = erfc(np.abs(z) / np.sqrt(2.0))
    return np.asarray(np.where(n >= MIN_SEASONS, p, np.nan), dtype=np.float64)


def trend(series: npt.ArrayLike) -> Trend:
    return Trend(slope=sens_slope(series), p_value=mann_kendall_p(series))
