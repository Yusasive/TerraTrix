from __future__ import annotations

from enum import StrEnum


class Hazard(StrEnum):
    FLOOD = "flood"
    DROUGHT = "drought"
    HEAT = "heat"


class Crop(StrEnum):
    MAIZE = "maize"
    RICE = "rice"
    SORGHUM = "sorghum"
    CASSAVA = "cassava"
    YAM = "yam"
    COWPEA = "cowpea"


class RiskLevel(StrEnum):
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    EXTREME = "EXTREME"


class ConfidenceLevel(StrEnum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"


def round_half_up(x: float) -> int:
    """Round to the nearest integer, halves away from zero for non-negative scores.

    Python's built-in round() uses banker's rounding (72.5 -> 72), which would make
    scores depend on an implementation detail. Scores are always >= 0.
    """
    return int(x + 0.5)


def band_for(score: int, bands: dict[RiskLevel, tuple[int, int]]) -> RiskLevel:
    for level, (lo, hi) in bands.items():
        if lo <= score <= hi:
            return level
    raise ValueError(f"score {score} outside configured bands")
