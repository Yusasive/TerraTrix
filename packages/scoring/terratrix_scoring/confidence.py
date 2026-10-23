"""Confidence score and label (TRD §18.7)."""

from __future__ import annotations

from dataclasses import dataclass

from terratrix_scoring.config import ModelConfig
from terratrix_scoring.types import ConfidenceLevel


def _clip01(x: float) -> float:
    return min(1.0, max(0.0, x))


@dataclass(frozen=True)
class ConfidenceParts:
    resolution_factor: float
    """1.0 when 30 m flood data exists and climate cells are fully inside Nigeria."""
    source_agreement: float
    """CHIRPS vs ERA5-Land seasonal rainfall correlation for the cell (may be negative)."""
    record_completeness: float
    """Share of the historical record with valid data."""
    s1_seasons_observed: int
    """Usable Sentinel-1 peak-season acquisitions at the point."""
    missing_indicators: int = 0
    """Number of configured indicators that were unavailable for this report."""


@dataclass(frozen=True)
class Confidence:
    score: float
    level: ConfidenceLevel


def confidence(parts: ConfidenceParts, cfg: ModelConfig) -> Confidence:
    c = cfg.confidence
    w = c.weights
    flood_coverage = min(1.0, parts.s1_seasons_observed / c.s1_full_coverage_seasons)
    raw = (
        w["resolution"] * _clip01(parts.resolution_factor)
        + w["source_agreement"] * _clip01(parts.source_agreement)
        + w["completeness"] * _clip01(parts.record_completeness)
        + w["flood_coverage"] * _clip01(flood_coverage)
    )
    raw -= cfg.missing_indicator_confidence_penalty * parts.missing_indicators
    score = round(_clip01(raw), 2)

    if score >= c.high_threshold:
        level = ConfidenceLevel.HIGH
    elif score >= c.medium_threshold:
        level = ConfidenceLevel.MEDIUM
    else:
        level = ConfidenceLevel.LOW
    return Confidence(score=score, level=level)
