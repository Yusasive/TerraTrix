"""Composite score with max-hazard floor (TRD §18.4, §18.5)."""

from __future__ import annotations

from dataclasses import dataclass

from terratrix_scoring.config import ModelConfig
from terratrix_scoring.subscore import HazardResult
from terratrix_scoring.types import Crop, Hazard, RiskLevel, band_for, round_half_up

# Tie-break order for dominant hazard when two sub-scores are equal. Flood first
# because it is the only plot-level (30 m) hazard and the most actionable.
_DOMINANCE_ORDER = (Hazard.FLOOD, Hazard.DROUGHT, Hazard.HEAT)


@dataclass(frozen=True)
class CompositeResult:
    score: int
    level: RiskLevel
    dominant_hazard: Hazard
    weighted: float
    floor: float


def dominant_hazard(scores: dict[Hazard, int]) -> Hazard:
    return max(_DOMINANCE_ORDER, key=lambda h: (scores[h], -_DOMINANCE_ORDER.index(h)))


def composite(
    flood: HazardResult,
    drought: HazardResult,
    heat: HazardResult,
    crop: Crop,
    cfg: ModelConfig,
) -> CompositeResult:
    """weighted = Σ w_h × s_h; floor = f × max(s_h); composite = round(max(weighted, floor)).

    The floor stops a single extreme hazard being averaged away (flood 95 with
    drought 10 must not read as "moderate").
    """
    for expected, result in ((Hazard.FLOOD, flood), (Hazard.DROUGHT, drought), (Hazard.HEAT, heat)):
        if result.hazard is not expected:
            raise ValueError(f"expected {expected} result, got {result.hazard}")

    scores = {Hazard.FLOOD: flood.score, Hazard.DROUGHT: drought.score, Hazard.HEAT: heat.score}
    weights = cfg.composite.crop_weights[crop]

    weighted = sum(weights[h] * s for h, s in scores.items())
    floor = cfg.composite.max_hazard_floor * max(scores.values())
    score = min(100, round_half_up(max(weighted, floor)))

    return CompositeResult(
        score=score,
        level=band_for(score, cfg.bands),
        dominant_hazard=dominant_hazard(scores),
        weighted=weighted,
        floor=floor,
    )
