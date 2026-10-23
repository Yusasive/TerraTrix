import pytest
from hypothesis import given
from hypothesis import strategies as st

from terratrix_scoring import (
    ConfidenceLevel,
    ConfidenceParts,
    Crop,
    Hazard,
    HazardResult,
    ModelConfig,
    RiskLevel,
    composite,
    confidence,
    subscore,
)
from terratrix_scoring.subscore import IndicatorInput

pct = st.floats(min_value=0, max_value=100, allow_nan=False)


def fixed(hazard: Hazard, score: int, cfg: ModelConfig) -> HazardResult:
    """A hazard result with every indicator at the same percentile."""
    names = cfg.subscores[hazard]
    trend_p = {n: 0.01 for n in cfg.trend_indicators}
    return subscore(hazard, {n: IndicatorInput(float(score), trend_p.get(n)) for n in names}, cfg)


# --- Sub-scores -----------------------------------------------------------


def test_subscore_weighted_mean(cfg: ModelConfig) -> None:
    result = subscore(
        Hazard.HEAT,
        {
            "HEAT_DAYS": IndicatorInput(80),
            "HEAT_FREQ": IndicatorInput(60),
            "HEAT_TREND": IndicatorInput(90, trend_p_value=0.05),
        },
        cfg,
    )
    # 0.50*80 + 0.35*60 + 0.15*90 = 74.5 -> 75 (half up)
    assert result.score == 75
    assert result.level is RiskLevel.EXTREME


def test_insignificant_trend_is_neutral(cfg: ModelConfig) -> None:
    result = subscore(
        Hazard.HEAT,
        {
            "HEAT_DAYS": IndicatorInput(80),
            "HEAT_FREQ": IndicatorInput(60),
            "HEAT_TREND": IndicatorInput(90, trend_p_value=0.40),
        },
        cfg,
    )
    assert result.percentiles["HEAT_TREND"] == 50
    # 0.50*80 + 0.35*60 + 0.15*50 = 68.5 -> 69 (half up; built-in round() would give 68)
    assert result.score == 69


def test_missing_indicator_weight_is_redistributed(cfg: ModelConfig) -> None:
    flood = {
        "HAND": IndicatorInput(80),
        "DIST_RIVER": IndicatorInput(80),
        "GSW_OCC_500M": IndicatorInput(80),
        "RX5DAY": IndicatorInput(80),
        # INUND_FREQ missing: no Sentinel-1 yet
    }
    result = subscore(Hazard.FLOOD, flood, cfg)
    assert result.missing == {"INUND_FREQ"}
    assert sum(result.weights.values()) == pytest.approx(1.0)
    assert result.weights["HAND"] == pytest.approx(0.30 / 0.65)
    assert result.score == 80


def test_subscore_rejects_unknown_and_empty(cfg: ModelConfig) -> None:
    with pytest.raises(ValueError, match="unknown"):
        subscore(Hazard.HEAT, {"HAND": IndicatorInput(50)}, cfg)
    with pytest.raises(ValueError, match="no heat indicators"):
        subscore(Hazard.HEAT, {}, cfg)
    with pytest.raises(ValueError, match="outside"):
        subscore(Hazard.HEAT, {"HEAT_DAYS": IndicatorInput(101)}, cfg)


# --- Composite ------------------------------------------------------------


def test_trd_worked_example(cfg: ModelConfig) -> None:
    """TRD §18.5: flood 85, drought 60, heat 55, maize -> weighted 67.5, floor 72.25, 72."""
    result = composite(
        fixed(Hazard.FLOOD, 85, cfg),
        fixed(Hazard.DROUGHT, 60, cfg),
        fixed(Hazard.HEAT, 55, cfg),
        Crop.MAIZE,
        cfg,
    )
    assert result.weighted == pytest.approx(67.5)
    assert result.floor == pytest.approx(72.25)
    assert result.score == 72
    assert result.level is RiskLevel.HIGH
    assert result.dominant_hazard is Hazard.FLOOD


def test_single_extreme_hazard_is_not_averaged_away(cfg: ModelConfig) -> None:
    result = composite(
        fixed(Hazard.FLOOD, 95, cfg),
        fixed(Hazard.DROUGHT, 10, cfg),
        fixed(Hazard.HEAT, 10, cfg),
        Crop.YAM,
        cfg,
    )
    assert result.score == 81  # 0.85 * 95 = 80.75
    assert result.level is RiskLevel.EXTREME


def test_composite_checks_argument_order(cfg: ModelConfig) -> None:
    with pytest.raises(ValueError, match="expected flood"):
        composite(
            fixed(Hazard.DROUGHT, 50, cfg),
            fixed(Hazard.FLOOD, 50, cfg),
            fixed(Hazard.HEAT, 50, cfg),
            Crop.MAIZE,
            cfg,
        )


@given(f=pct, d=pct, h=pct, crop=st.sampled_from(list(Crop)))
def test_composite_properties(cfg: ModelConfig, f: float, d: float, h: float, crop: Crop) -> None:
    fr, dr, hr = (
        fixed(Hazard.FLOOD, round(f), cfg),
        fixed(Hazard.DROUGHT, round(d), cfg),
        fixed(Hazard.HEAT, round(h), cfg),
    )
    result = composite(fr, dr, hr, crop, cfg)
    top = max(fr.score, dr.score, hr.score)
    assert 0 <= result.score <= 100
    assert result.score >= int(cfg.composite.max_hazard_floor * top)
    assert result.score <= top  # a weighted mean or floor can never exceed the max


@given(
    f=st.integers(0, 99),
    d=st.integers(0, 100),
    h=st.integers(0, 100),
    crop=st.sampled_from(list(Crop)),
)
def test_composite_monotonic_in_each_hazard(
    cfg: ModelConfig, f: int, d: int, h: int, crop: Crop
) -> None:
    base = composite(
        fixed(Hazard.FLOOD, f, cfg),
        fixed(Hazard.DROUGHT, d, cfg),
        fixed(Hazard.HEAT, h, cfg),
        crop,
        cfg,
    )
    worse = composite(
        fixed(Hazard.FLOOD, f + 1, cfg),
        fixed(Hazard.DROUGHT, d, cfg),
        fixed(Hazard.HEAT, h, cfg),
        crop,
        cfg,
    )
    assert worse.score >= base.score


@given(
    values=st.dictionaries(
        st.sampled_from(["DRT_FREQ", "DRY_SPELLS", "CDD_MAX", "ONSET_SD", "RAIN_SEASON"]),
        pct,
        min_size=1,
    )
)
def test_subscore_bounded(cfg: ModelConfig, values: dict[str, float]) -> None:
    result = subscore(Hazard.DROUGHT, {k: IndicatorInput(v) for k, v in values.items()}, cfg)
    assert min(values.values()) - 0.5 <= result.score <= max(values.values()) + 0.5


# --- Confidence -----------------------------------------------------------


def test_confidence_levels(cfg: ModelConfig) -> None:
    full = ConfidenceParts(1.0, 1.0, 1.0, s1_seasons_observed=9)
    assert confidence(full, cfg).score == 1.0
    assert confidence(full, cfg).level is ConfidenceLevel.HIGH

    # TRD example-ish: good data but only 3 radar seasons -> 0.9
    partial = ConfidenceParts(1.0, 1.0, 1.0, s1_seasons_observed=3)
    assert confidence(partial, cfg).score == pytest.approx(0.9)

    poor = ConfidenceParts(0.5, 0.2, 0.6, s1_seasons_observed=0)
    assert confidence(poor, cfg).level is ConfidenceLevel.LOW


def test_confidence_clips_negative_agreement_and_penalizes_missing(cfg: ModelConfig) -> None:
    parts = ConfidenceParts(1.0, -0.4, 1.0, s1_seasons_observed=6)
    assert confidence(parts, cfg).score == pytest.approx(0.70)
    missing = ConfidenceParts(1.0, 1.0, 1.0, s1_seasons_observed=0, missing_indicators=1)
    assert confidence(missing, cfg).score == pytest.approx(0.65)
    assert confidence(missing, cfg).level is ConfidenceLevel.MEDIUM
