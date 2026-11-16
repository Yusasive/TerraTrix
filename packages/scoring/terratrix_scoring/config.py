"""Model configuration: loading and validation of configs/vX.Y.yaml."""

from __future__ import annotations

import math
from functools import cache
from importlib import resources
from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from terratrix_scoring.types import Crop, Hazard, RiskLevel

_WEIGHT_TOLERANCE = 1e-9


def _sums_to_one(weights: dict[str, float] | dict[Hazard, float]) -> bool:
    return math.isclose(sum(weights.values()), 1.0, abs_tol=_WEIGHT_TOLERANCE)


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class CompositeConfig(_Frozen):
    max_hazard_floor: float = Field(ge=0, le=1)
    crop_weights: dict[Crop, dict[Hazard, float]]

    @model_validator(mode="after")
    def _check(self) -> Self:
        missing = set(Crop) - set(self.crop_weights)
        if missing:
            raise ValueError(f"crop_weights missing crops: {sorted(missing)}")
        for crop, weights in self.crop_weights.items():
            if set(weights) != set(Hazard):
                raise ValueError(f"crop_weights[{crop}] must define exactly {sorted(Hazard)}")
            if not _sums_to_one(weights):
                raise ValueError(f"crop_weights[{crop}] must sum to 1")
        return self


class ConfidenceConfig(_Frozen):
    weights: dict[str, float]
    s1_full_coverage_seasons: int = Field(gt=0)
    # Resolution factor when flood comes from the cell average, not the 30 m stack (R21).
    cell_flood_resolution_factor: float = Field(default=1.0, gt=0, le=1)
    high_threshold: float
    medium_threshold: float

    @model_validator(mode="after")
    def _check(self) -> Self:
        expected = {"resolution", "source_agreement", "completeness", "flood_coverage"}
        if set(self.weights) != expected:
            raise ValueError(f"confidence.weights must define exactly {sorted(expected)}")
        if not _sums_to_one(self.weights):
            raise ValueError("confidence.weights must sum to 1")
        if not 0 < self.medium_threshold < self.high_threshold <= 1:
            raise ValueError("require 0 < medium_threshold < high_threshold <= 1")
        return self


class ReasonsConfig(_Frozen):
    min_percentile: float = Field(ge=0, le=100)
    per_hazard: int = Field(ge=1)


class ModelConfig(_Frozen):
    model_version: str
    bands: dict[RiskLevel, tuple[int, int]]
    subscores: dict[Hazard, dict[str, float]]
    inverted: frozenset[str]
    trend_indicators: frozenset[str]
    trend_significance_p: float = Field(gt=0, lt=1)
    missing_indicator_confidence_penalty: float = Field(ge=0, le=1)
    composite: CompositeConfig
    confidence: ConfidenceConfig
    reasons: ReasonsConfig
    historical_years_allowed: tuple[int, ...]
    calendar_version: str

    @model_validator(mode="after")
    def _check(self) -> Self:
        # Bands must be ordered, contiguous and cover 0..100 exactly.
        ordered = [self.bands[level] for level in RiskLevel if level in self.bands]
        if len(ordered) != len(RiskLevel):
            raise ValueError("bands must define every RiskLevel")
        expected_lo = 0
        for lo, hi in ordered:
            if lo != expected_lo or hi < lo:
                raise ValueError("bands must be contiguous and ascending from 0")
            expected_lo = hi + 1
        if expected_lo != 101:
            raise ValueError("bands must end at 100")

        if set(self.subscores) != set(Hazard):
            raise ValueError(f"subscores must define exactly {sorted(Hazard)}")
        all_indicators: set[str] = set()
        for hazard, weights in self.subscores.items():
            if not _sums_to_one(weights):
                raise ValueError(f"subscores[{hazard}] weights must sum to 1")
            all_indicators |= set(weights)
        unknown = (self.inverted | self.trend_indicators) - all_indicators
        if unknown:
            raise ValueError(f"unknown indicators referenced: {sorted(unknown)}")
        return self

    def hazard_of(self, indicator: str) -> Hazard:
        for hazard, weights in self.subscores.items():
            if indicator in weights:
                return hazard
        raise KeyError(indicator)


def parse_config(raw: dict[str, object]) -> ModelConfig:
    return ModelConfig.model_validate(raw)


def load_config_file(path: Path) -> ModelConfig:
    with path.open(encoding="utf-8") as fh:
        return parse_config(yaml.safe_load(fh))


def packaged_text(relative_path: str) -> str:
    """Read a file shipped under configs/, e.g. "v1.0.yaml" or "calendars/v1.0.yaml"."""
    # Installed wheel: configs are force-included as terratrix_scoring/_configs.
    packaged = resources.files("terratrix_scoring").joinpath("_configs", relative_path)
    if packaged.is_file():
        return packaged.read_text(encoding="utf-8")
    # Editable / workspace install: configs/ sits next to the package directory.
    source_tree = Path(__file__).resolve().parent.parent / "configs" / relative_path
    if source_tree.is_file():
        return source_tree.read_text(encoding="utf-8")
    raise FileNotFoundError(f"no packaged config {relative_path!r}")


@cache
def load_config(version: str = "1.0") -> ModelConfig:
    """Load and validate a packaged model configuration (cached per version)."""
    return parse_config(yaml.safe_load(packaged_text(f"v{version}.yaml")))
