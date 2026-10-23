"""Hazard sub-scores: weighted mean of normalized indicators (TRD §18.3)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from terratrix_scoring.config import ModelConfig
from terratrix_scoring.types import Hazard, RiskLevel, band_for, round_half_up

NEUTRAL_PERCENTILE = 50.0


@dataclass(frozen=True)
class IndicatorInput:
    """One indicator's percentile (already inverted where configured).

    `trend_p_value` is only meaningful for trend indicators: a trend that is not
    significant contributes the neutral value 50 instead of its percentile.
    """

    percentile: float
    trend_p_value: float | None = None


@dataclass(frozen=True)
class HazardResult:
    hazard: Hazard
    score: int
    level: RiskLevel
    # Effective percentile used per indicator, after trend neutralization.
    percentiles: Mapping[str, float]
    # Weight actually applied per indicator, after redistributing missing ones.
    weights: Mapping[str, float]
    missing: frozenset[str] = field(default_factory=frozenset)

    def contribution(self, indicator: str) -> float:
        return self.weights[indicator] * self.percentiles[indicator]


def subscore(
    hazard: Hazard,
    indicators: Mapping[str, IndicatorInput | None],
    cfg: ModelConfig,
) -> HazardResult:
    """Compute one hazard sub-score.

    Indicators absent from `indicators` (or mapped to None) are treated as missing:
    their weight is redistributed proportionally over the available ones
    (ARCHITECTURE §8.6, the INUND_FREQ-before-Sentinel-1 case). At least one
    indicator must be available.
    """
    configured = cfg.subscores[hazard]
    unknown = set(indicators) - set(configured)
    if unknown:
        raise ValueError(f"unknown {hazard} indicators: {sorted(unknown)}")

    available: dict[str, float] = {}
    for name in configured:
        inp = indicators.get(name)
        if inp is None:
            continue
        if not 0.0 <= inp.percentile <= 100.0:
            raise ValueError(f"{name} percentile {inp.percentile} outside 0..100")
        pct = inp.percentile
        if name in cfg.trend_indicators and (
            inp.trend_p_value is None or inp.trend_p_value >= cfg.trend_significance_p
        ):
            pct = NEUTRAL_PERCENTILE
        available[name] = pct

    if not available:
        raise ValueError(f"no {hazard} indicators available")

    total_weight = sum(configured[name] for name in available)
    weights = {name: configured[name] / total_weight for name in available}
    raw = sum(weights[name] * pct for name, pct in available.items())
    score = min(100, round_half_up(raw))

    return HazardResult(
        hazard=hazard,
        score=score,
        level=band_for(score, cfg.bands),
        percentiles=available,
        weights=weights,
        missing=frozenset(set(configured) - set(available)),
    )
