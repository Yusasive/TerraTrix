"""TerraTrix scoring model.

Pure functions only: no database, network or file I/O beyond loading the
packaged model configuration. The same code runs in the pipeline, the API and
the backtest, which is what makes reports reproducible (ARCHITECTURE §7.1).
"""

from terratrix_scoring.composite import CompositeResult, composite, dominant_hazard
from terratrix_scoring.confidence import Confidence, ConfidenceParts, confidence
from terratrix_scoring.config import ModelConfig, load_config
from terratrix_scoring.normalize import percentile_from_quantiles
from terratrix_scoring.policy import PolicyRuleSet, Recommendation, RiskFacts, evaluate
from terratrix_scoring.reasons import Reason, select_reasons
from terratrix_scoring.subscore import HazardResult, subscore
from terratrix_scoring.types import ConfidenceLevel, Crop, Hazard, RiskLevel, band_for

__all__ = [
    "CompositeResult",
    "Confidence",
    "ConfidenceLevel",
    "ConfidenceParts",
    "Crop",
    "Hazard",
    "HazardResult",
    "ModelConfig",
    "PolicyRuleSet",
    "Reason",
    "Recommendation",
    "RiskFacts",
    "RiskLevel",
    "band_for",
    "composite",
    "confidence",
    "dominant_hazard",
    "evaluate",
    "load_config",
    "percentile_from_quantiles",
    "select_reasons",
    "subscore",
]
