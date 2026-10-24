"""Indicator functions against hand-computed fixtures (M0-D2)."""

import math

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from scipy import stats

from terratrix_scoring.indicators import (
    dry_spell_count,
    heat_indicators,
    hot_days,
    mann_kendall_p,
    max_dry_run,
    max_n_day_total,
    onset_day,
    onset_sd,
    rainfall_indicators,
    seasonal_total,
    sens_slope,
    share_at_or_below,
    spi,
)

NAN = float("nan")

# Dry days (< 1 mm) marked D:  D  D  -  D  D  D  D  D  D  D  D  -  D
SEASON = [0, 0.5, 5, 0, 0, 0, 0, 0, 0.9, 0, 0, 3, 0]


# --- dry days, dry spells, totals -------------------------------------------------


def test_seasonal_total() -> None:
    assert seasonal_total(SEASON) == pytest.approx(9.4)


def test_max_dry_run() -> None:
    # 0.9 mm counts as dry, so days 3..10 form one 8-day run.
    assert max_dry_run(SEASON) == 8


def test_dry_spell_count() -> None:
    assert dry_spell_count(SEASON) == 1  # only the 8-day run is >= 7
    assert dry_spell_count(SEASON, min_days=2) == 2  # 8-day run and the opening 2-day run
    # A run cut off by the end of the window still counts at its visible length.
    assert dry_spell_count([5, 0, 0, 0, 0, 0, 0, 0]) == 1


def test_season_with_missing_day_is_nan() -> None:
    gappy = [*SEASON[:-1], NAN]
    assert math.isnan(max_dry_run(gappy))
    assert math.isnan(dry_spell_count(gappy))
    assert math.isnan(seasonal_total(gappy))


def test_max_five_day_total() -> None:
    # Five-day sums: 30, 35, 55 -> 55 (days 2..6: 20 + 0 + 0 + 5 + 30).
    assert max_n_day_total([0, 10, 20, 0, 0, 5, 30]) == pytest.approx(55)
    with pytest.raises(ValueError, match="at least 5"):
        max_n_day_total([1, 2, 3])


# --- SPI -------------------------------------------------------------------------


WET_TOTALS = [412.0, 530.5, 388.0, 610.2, 455.0, 498.7, 351.3, 575.0, 640.8, 420.4, 505.0, 470.9]


def _thom(x: list[float]) -> tuple[float, float]:
    mean = sum(x) / len(x)
    a = math.log(mean) - sum(math.log(v) for v in x) / len(x)
    shape = (1 + math.sqrt(1 + 4 * a / 3)) / (4 * a)
    return shape, mean / shape


def test_thom_estimator_hand_value() -> None:
    # x = 1, e, e^2: mean ln x = 1, A = ln(3.70245) - 1 = 0.308994 -> shape 1.77048.
    shape, _ = _thom([1, math.e, math.e**2])
    assert shape == pytest.approx(1.77048, abs=1e-5)


def test_spi_matches_gamma_then_normal() -> None:
    shape, scale = _thom(WET_TOTALS)
    expected = [stats.norm.ppf(stats.gamma.cdf(v, shape, scale=scale)) for v in WET_TOTALS]
    assert spi(WET_TOTALS) == pytest.approx(expected, abs=1e-9)


def test_spi_dry_seasons_use_mixed_distribution() -> None:
    # 2 of 12 seasons had no rain: H(0) = q = 2/12, SPI = inverse normal of 1/6.
    totals = [0.0, 0.0, *WET_TOTALS[:10]]
    out = spi(totals)
    assert out[0] == pytest.approx(-0.96742, abs=1e-5)
    assert out[1] == out[0]


def test_spi_orders_seasons_and_is_bounded() -> None:
    out = spi(WET_TOTALS)
    assert np.all(np.diff(out[np.argsort(WET_TOTALS)]) > 0)
    assert np.all(np.abs(out) <= 3.09)


def test_spi_is_roughly_standard_normal_on_gamma_data() -> None:
    rng = np.random.default_rng(7)
    out = spi(rng.gamma(shape=4.0, scale=120.0, size=3000))
    assert abs(out.mean()) < 0.05
    assert out.std() == pytest.approx(1.0, abs=0.05)


def test_spi_not_fitted_without_enough_wet_seasons_or_spread() -> None:
    assert np.isnan(spi([0.0] * 5 + WET_TOTALS[:7])).all()  # 7 wet seasons < 10
    assert np.isnan(spi([500.0] * 12)).all()  # no spread


def test_drought_frequency() -> None:
    assert share_at_or_below([-1.5, -1.0, -0.2, 0.4, NAN], -1.0) == pytest.approx(0.5)


# --- onset -----------------------------------------------------------------------


def _onset_series() -> list[float]:
    # Search 25 days -> needs 25 + 3 + 30 - 1 = 57 days.
    p = [0.0] * 57
    p[1] = 25.0  # false start: followed by 15 dry days
    p[20] = 25.0  # real start
    for d in range(25, 57, 5):
        p[d] = 2.0  # rain every 5 days afterwards, so no 10-day dry spell
    return p


def test_onset_skips_false_start() -> None:
    # Day 1 alone passes the 20 mm test but days 2..16 are dry (15 >= 10).
    # The first 3-day window reaching day 20 starts on day 18.
    assert onset_day(_onset_series(), search_days=25) == 18


def test_onset_none_found() -> None:
    p = _onset_series()
    p[20] = 15.0  # never reaches 20 mm over 3 days
    assert math.isnan(onset_day(p, search_days=25))


def test_onset_needs_full_lookahead() -> None:
    with pytest.raises(ValueError, match="needs 57"):
        onset_day([0.0] * 56, search_days=25)


def test_onset_sd() -> None:
    # Onsets 10, 20, 30 (plus a failed year): sample SD = 10.
    assert onset_sd([10, 20, NAN, 30]) == pytest.approx(10.0)
    assert math.isnan(onset_sd([12, NAN, NAN]))


# --- trend -----------------------------------------------------------------------


def test_sens_slope_hand_value() -> None:
    # Pair slopes of [1, 3, 2, 5]: 2, 0.5, 4/3, -1, 1, 3 -> median (1 + 4/3) / 2.
    assert sens_slope([1, 3, 2, 5]) == pytest.approx(7 / 6)


def test_mann_kendall_hand_value() -> None:
    # S = 4, var = 4*3*13/18 = 8.667, Z = (4 - 1)/sqrt(var) = 1.0190 -> p = 0.3082.
    assert mann_kendall_p([1, 3, 2, 5]) == pytest.approx(0.308180, abs=1e-6)


def test_mann_kendall_tie_correction() -> None:
    # Two tie groups of 2: var = (156 - 2*18)/18 = 6.667, S = 4, Z = 1.1619 -> p = 0.2453.
    assert mann_kendall_p([1, 1, 2, 2]) == pytest.approx(0.245278, abs=1e-6)


def test_trend_flat_and_short_series() -> None:
    assert mann_kendall_p([3, 3, 3, 3]) == pytest.approx(1.0)
    assert sens_slope([3, 3, 3, 3]) == 0
    assert math.isnan(sens_slope([1, 2, 3]))  # fewer than 4 seasons


def test_trend_ignores_missing_seasons() -> None:
    assert sens_slope([1, NAN, 3, 4, 5]) == pytest.approx(1.0)


def _mk_p_bruteforce(y: list[float]) -> float:
    n = len(y)
    s = sum(np.sign(y[j] - y[i]) for i in range(n) for j in range(i + 1, n))
    _, counts = np.unique(y, return_counts=True)
    var = (n * (n - 1) * (2 * n + 5) - sum(t * (t - 1) * (2 * t + 5) for t in counts)) / 18
    if s == 0 or var == 0:
        return 1.0
    z = (s - np.sign(s)) / math.sqrt(var)
    return math.erfc(abs(z) / math.sqrt(2))


series = st.lists(st.integers(min_value=0, max_value=12).map(float), min_size=4, max_size=30)


@settings(max_examples=200)
@given(series)
def test_sens_slope_matches_scipy(y: list[float]) -> None:
    expected = stats.theilslopes(y, np.arange(len(y))).slope
    assert sens_slope(y) == pytest.approx(expected, abs=1e-9)


@settings(max_examples=200)
@given(series)
def test_mann_kendall_matches_bruteforce(y: list[float]) -> None:
    assert mann_kendall_p(y) == pytest.approx(_mk_p_bruteforce(y), abs=1e-12)


# --- heat ------------------------------------------------------------------------


def test_hot_days_strictly_above_threshold() -> None:
    assert hot_days([34.0, 35.0, 35.1, 36.0], 35.0) == 2
    assert math.isnan(hot_days([36.0, NAN], 35.0))


def test_heat_indicators() -> None:
    # Hot days per season: 0, 2, 5, 6, 7 -> mean 4, 3 of 5 seasons >= 5.
    seasons = [[40.0] * k + [30.0] * (10 - k) for k in (0, 2, 5, 6, 7)]
    values, p = heat_indicators(seasons, 35.0)
    assert values["HEAT_DAYS"] == pytest.approx(4.0)
    assert values["HEAT_FREQ"] == pytest.approx(0.6)
    # Pair slopes sorted: 1, 1, 1, 5/3, 1.75, 2, 2, 2, 2.5, 3 -> median (1.75 + 2) / 2.
    assert values["HEAT_TREND"] == pytest.approx(1.875)
    assert 0 < p["HEAT_TREND"] < 0.1


# --- whole-window aggregation and broadcasting -------------------------------------


def _fake_precip(rng: np.random.Generator, seasons: int = 30, days: int = 120) -> np.ndarray:
    wet = rng.random((seasons, days)) < 0.35
    return np.where(wet, rng.gamma(0.8, 12.0, (seasons, days)), 0.0)


def test_rainfall_indicators_codes_and_ranges() -> None:
    p = _fake_precip(np.random.default_rng(1))
    values, pvals = rainfall_indicators(p, onsets=np.arange(30.0))
    assert set(values) == {
        "RAIN_SEASON",
        "DRT_FREQ",
        "CDD_MAX",
        "DRY_SPELLS",
        "RAIN_TREND",
        "RX5DAY",
        "ONSET_SD",
    }
    assert set(pvals) == {"RAIN_TREND"}
    assert values["RAIN_SEASON"] == pytest.approx(p.sum(axis=-1).mean())
    assert 0 <= values["DRT_FREQ"] <= 1
    assert values["RX5DAY"] > 0
    assert 0 <= pvals["RAIN_TREND"] <= 1


def test_vectorized_over_pixels_matches_single_pixel() -> None:
    rng = np.random.default_rng(2)
    block = np.stack([_fake_precip(rng) for _ in range(4)])  # (pixels, seasons, days)
    block[2, 5, 10] = NAN  # one missing day in one pixel's season
    together, p_together = rainfall_indicators(block)
    for px in range(4):
        alone, p_alone = rainfall_indicators(block[px])
        for code, value in alone.items():
            if code == "DRT_FREQ":  # national baseline: depends on the other pixels
                continue
            assert together[code][px] == pytest.approx(value, nan_ok=True), code
        assert p_together["RAIN_TREND"][px] == pytest.approx(p_alone["RAIN_TREND"])


def _onset_bruteforce(p: list[float], search_days: int) -> float:
    """Appendix B rule written as a plain loop over candidate days."""
    for d in range(search_days):
        if sum(p[d : d + 3]) < 20:
            continue
        run = longest = 0
        for v in p[d + 3 : d + 33]:
            run = run + 1 if v < 1 else 0
            longest = max(longest, run)
        if longest < 10:
            return float(d)
    return NAN


# Days are mostly dry with occasional showers and storms, so all branches of the rule occur.
rain_day = st.sampled_from([0.0, 0.0, 0.0, 0.0, 0.5, 2.0, 8.0, 25.0])


@settings(max_examples=300)
@given(st.lists(rain_day, min_size=50, max_size=50))
def test_onset_matches_bruteforce(p: list[float]) -> None:
    got = onset_day(p, search_days=18)  # needs 18 + 3 + 30 - 1 = 50 days
    assert got == pytest.approx(_onset_bruteforce(p, 18), nan_ok=True)


def test_season_values_and_aggregate_match_one_shot() -> None:
    from terratrix_scoring.indicators import aggregate_rainfall, season_values

    p = _fake_precip(np.random.default_rng(3))
    per_season = season_values(p)  # (seasons,) per key
    values, pvals = aggregate_rainfall(per_season)
    one_shot, p_one = rainfall_indicators(p)
    assert values == pytest.approx(one_shot)
    assert pvals == pytest.approx(p_one)


def test_drought_frequency_uses_national_baseline() -> None:
    # Two pixels with the same year-to-year variability; one has half the rain.
    rng = np.random.default_rng(5)
    wet = rng.gamma(8.0, 100.0, 30)
    totals = np.stack([wet, wet * 0.5])
    seasons = {"total": totals, "max_dry_run": totals, "dry_spells": totals, "max_5day": totals}
    from terratrix_scoring.indicators import aggregate_rainfall, spi

    values, _ = aggregate_rainfall(seasons)
    # The pooled driest ~16% of seasons fall almost all on the dry pixel (~32% of its seasons).
    assert values["DRT_FREQ"][1] > 0.25
    assert values["DRT_FREQ"][0] < 0.05
    # Against their own normal (per-pixel SPI) they would look identical.
    own = [share_at_or_below(spi(t), -1.0) for t in totals]
    assert own[0] == pytest.approx(own[1])
