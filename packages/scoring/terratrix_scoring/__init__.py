"""TerraTrix scoring model.

Pure functions only: no database, network or file I/O beyond loading the
packaged model configuration. The same code runs in the pipeline, the API and
the backtest, which is what makes reports reproducible (ARCHITECTURE §7.1).
"""

from terratrix_scoring.calendars import (
    Calendars,
    PlantingBucket,
    SeasonOutOfRangeError,
    SeasonWindow,
    Zone,
    load_calendars,
    resolve_bucket,
    season_window,
)
from terratrix_scoring.composite import CompositeResult, composite, dominant_hazard
from terratrix_scoring.confidence import Confidence, ConfidenceParts, confidence
from terratrix_scoring.config import ModelConfig, load_config
from terratrix_scoring.flood import FloodPoint, decode_pixel, score_flood
from terratrix_scoring.normalize import percentile_from_quantiles
from terratrix_scoring.policy import PolicyRuleSet, Recommendation, RiskFacts, evaluate
from terratrix_scoring.reasons import Reason, select_reasons
from terratrix_scoring.subscore import HazardResult, subscore
from terratrix_scoring.types import ConfidenceLevel, Crop, Hazard, RiskLevel, band_for

__all__ = [
    "Calendars",
    "CompositeResult",
    "Confidence",
    "ConfidenceLevel",
    "ConfidenceParts",
    "Crop",
    "FloodPoint",
    "Hazard",
    "HazardResult",
    "ModelConfig",
    "PlantingBucket",
    "PolicyRuleSet",
    "Reason",
    "Recommendation",
    "RiskFacts",
    "RiskLevel",
    "SeasonOutOfRangeError",
    "SeasonWindow",
    "Zone",
    "band_for",
    "composite",
    "confidence",
    "decode_pixel",
    "dominant_hazard",
    "evaluate",
    "load_calendars",
    "load_config",
    "percentile_from_quantiles",
    "resolve_bucket",
    "score_flood",
    "season_window",
    "select_reasons",
    "subscore",
]
