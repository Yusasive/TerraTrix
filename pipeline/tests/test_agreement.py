"""Source agreement: window totals and seasonal correlation on small known inputs."""

import numpy as np
import pytest

from terratrix_pipeline.compute.agreement import seasonal_correlation, window_totals


def test_window_totals_sum_the_window_per_pixel() -> None:
    series = np.arange(2 * 10, dtype=np.float32).reshape(2, 10)  # pixel 0: 0..9, pixel 1: 10..19
    totals = window_totals(series, np.array([2, 5]), 3)
    assert totals.tolist() == [2 + 3 + 4, 15 + 16 + 17]


def test_window_cut_off_by_the_end_of_the_series_is_nan() -> None:
    series = np.ones((2, 10), dtype=np.float32)
    totals = window_totals(series, np.array([8, 3]), 5)
    assert np.isnan(totals[0])  # runs past day 9
    assert totals[1] == 5.0


def test_window_with_a_missing_day_is_nan_not_a_short_sum() -> None:
    series = np.ones((1, 10), dtype=np.float32)
    series[0, 4] = np.nan
    assert np.isnan(window_totals(series, np.array([2]), 5)[0])
    assert window_totals(series, np.array([5]), 4)[0] == 4.0  # window avoids the gap


def test_correlation_perfect_inverse_and_constant() -> None:
    seasons = np.arange(12, dtype=np.float64)
    a = np.vstack([seasons, seasons, seasons, np.full(12, 5.0)])
    b = np.vstack([2 * seasons + 3, -seasons, np.sin(seasons) * 0 + seasons**2, seasons])
    r = seasonal_correlation(a, b)
    assert r[0] == pytest.approx(1.0)
    assert r[1] == pytest.approx(-1.0)
    assert 0.9 < r[2] < 1.0  # monotonic but not linear
    assert np.isnan(r[3])  # no variation in one source: no correlation


def test_too_few_seasons_gives_no_correlation_and_gaps_are_skipped() -> None:
    rng = np.random.default_rng(3)
    a = rng.normal(size=(2, 14))
    b = a * 2 + 1
    a[0, :6] = np.nan  # 8 valid seasons left: below the minimum of 10
    a[1, 0] = np.nan  # 13 valid: still enough
    r = seasonal_correlation(a, b)
    assert np.isnan(r[0])
    assert r[1] == pytest.approx(1.0)
