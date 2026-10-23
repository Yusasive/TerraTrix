"""Reason codes (TRD §18.9, Appendix C).

Selection is model logic and lives here. Text templates are part of the catalogue
so they can be localized later (TRD §27): only English ships in the MVP.
"""

from __future__ import annotations

import string
from collections.abc import Mapping
from dataclasses import dataclass

from terratrix_scoring.config import ModelConfig
from terratrix_scoring.subscore import HazardResult

# indicator -> reason code (Appendix C)
INDICATOR_REASON: dict[str, str] = {
    "INUND_FREQ": "FLD_HISTORICAL_INUNDATION",
    "HAND": "FLD_LOW_HAND",
    "DIST_RIVER": "FLD_NEAR_MAJOR_RIVER",
    "GSW_OCC_500M": "FLD_SEASONAL_WATER_NEARBY",
    "RX5DAY": "FLD_EXTREME_RAINFALL",
    "DRT_FREQ": "DRT_FREQUENT_DROUGHT",
    "DRY_SPELLS": "DRT_DRY_SPELLS",
    "CDD_MAX": "DRT_LONG_DRY_RUNS",
    "ONSET_SD": "DRT_ONSET_VARIABLE",
    "RAIN_SEASON": "DRT_LOW_SEASONAL_RAIN",
    "RAIN_TREND": "DRT_DECLINING_TREND",
    "HEAT_DAYS": "HT_SENSITIVE_STAGE_HEAT",
    "HEAT_FREQ": "HT_FREQUENT_HOT_SEASONS",
    "HEAT_TREND": "HT_RISING_TREND",
}

TEMPLATES: dict[str, dict[str, str]] = {
    "en": {
        "FLD_HISTORICAL_INUNDATION": (
            "Flooded in {n} of {m} recent peak flood seasons observed by satellite radar."
        ),
        "FLD_LOW_HAND": "Only {x} m above the nearest drainage channel.",
        "FLD_NEAR_MAJOR_RIVER": "About {d} km from a major river.",
        "FLD_SEASONAL_WATER_NEARBY": "Seasonal surface water is common within 500 m.",
        "FLD_EXTREME_RAINFALL": "Heavy multi-day rainfall events are frequent here.",
        "DRT_FREQUENT_DROUGHT": "{p}% of the last {years} seasons were drought seasons for this crop.",
        "DRT_DRY_SPELLS": "Averages {n} dry spells of 7+ days during the {crop} season.",
        "DRT_LONG_DRY_RUNS": "The longest dry run averages {n} days in the season.",
        "DRT_ONSET_VARIABLE": "Start of rains varies by about {n} days from year to year.",
        "DRT_LOW_SEASONAL_RAIN": "Season rainfall averages {mm} mm, lower than most farmland.",
        "DRT_DECLINING_TREND": "Season rainfall has declined significantly over {years} years.",
        "HT_SENSITIVE_STAGE_HEAT": "About {n} days above {t}°C during {stage} in an average season.",
        "HT_FREQUENT_HOT_SEASONS": "{p}% of seasons had damaging heat during {stage}.",
        "HT_RISING_TREND": "Hot days during {stage} have increased significantly over {years} years.",
        "DATA_LOW_CONFIDENCE": (
            "Data quality for this location is limited. Use this score with caution."
        ),
        "DATA_PRIVACY_MODE": (
            "Flood assessed at area level because exact location was not provided."
        ),
        "DATA_BORDER_CELL": "Part of this area lies outside the main data coverage.",
        "DATA_INDICATOR_UNAVAILABLE": (
            "Some flood history data is not yet available here, so confidence is reduced."
        ),
        "CROP_ATYPICAL_ZONE": "This crop is not commonly grown in this agro-ecological zone.",
    }
}


@dataclass(frozen=True)
class Reason:
    code: str
    text: str


class MissingTemplateVariable(KeyError):
    pass


def render(code: str, variables: Mapping[str, object], locale: str = "en") -> str:
    template = TEMPLATES[locale][code]
    needed = {name for _, name, _, _ in string.Formatter().parse(template) if name}
    missing = needed - set(variables)
    if missing:
        raise MissingTemplateVariable(f"{code} needs {sorted(missing)}")
    return template.format_map(dict(variables))


def select_reasons(
    result: HazardResult,
    variables: Mapping[str, Mapping[str, object]],
    cfg: ModelConfig,
    locale: str = "en",
) -> list[Reason]:
    """Pick up to `per_hazard` reasons from the top-contributing indicators.

    Only indicators at or above `min_percentile` qualify. Trend indicators only
    qualify when significant, which is already reflected by their neutral 50.
    `variables[indicator]` supplies the template values for that indicator.
    """
    candidates = [
        name for name, pct in result.percentiles.items() if pct >= cfg.reasons.min_percentile
    ]
    # Highest contribution first; indicator name breaks ties for determinism.
    candidates.sort(key=lambda n: (-result.contribution(n), n))
    reasons = []
    for name in candidates[: cfg.reasons.per_hazard]:
        code = INDICATOR_REASON[name]
        reasons.append(Reason(code=code, text=render(code, variables.get(name, {}), locale)))
    return reasons
