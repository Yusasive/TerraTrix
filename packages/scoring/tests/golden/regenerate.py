"""Regenerate cases.json: `uv run python packages/scoring/tests/golden/regenerate.py`.

Inputs are the hand-written CASES below. Outputs are recorded from the current model.
Run this only for a deliberate model, policy or config change, and review the diff of
cases.json like any other change: every changed number is a changed customer report.
"""

from __future__ import annotations

import json
import string
from pathlib import Path
from typing import Any

from terratrix_scoring import (
    ConfidenceParts,
    Crop,
    Hazard,
    RiskFacts,
    composite,
    confidence,
    evaluate,
    load_config,
    select_reasons,
    subscore,
)
from terratrix_scoring.policy import DEFAULT_POLICY_VERSION, DEFAULT_RULES
from terratrix_scoring.reasons import INDICATOR_REASON, TEMPLATES
from terratrix_scoring.subscore import IndicatorInput

OUT = Path(__file__).with_name("cases.json")
MODEL_VERSION = "1.0"

FLOOD = ("INUND_FREQ", "HAND", "DIST_RIVER", "GSW_OCC_500M", "RX5DAY")
DROUGHT = ("DRT_FREQ", "DRY_SPELLS", "CDD_MAX", "ONSET_SD", "RAIN_SEASON", "RAIN_TREND")
HEAT = ("HEAT_DAYS", "HEAT_FREQ", "HEAT_TREND")


def pcts(codes: tuple[str, ...], value: float, **override: float | None) -> dict[str, float | None]:
    """Same percentile for every indicator, with per-indicator overrides (None = missing)."""
    return {c: override.get(c, value) for c in codes}


def case(
    name: str,
    crop: str,
    flood: dict[str, float | None],
    drought: dict[str, float | None],
    heat: dict[str, float | None],
    *,
    state: str = "Kaduna",
    trend_p: dict[str, float] | None = None,
    parts: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "name": name,
        "crop": crop,
        "state": state,
        "percentiles": {"flood": flood, "drought": drought, "heat": heat},
        "trend_p": trend_p or {"RAIN_TREND": 0.01, "HEAT_TREND": 0.01},
        "confidence": parts
        or {
            "resolution_factor": 1.0,
            "source_agreement": 0.8,
            "record_completeness": 1.0,
            "s1_seasons_observed": 6,
            "missing_indicators": 0,
        },
    }


S1_NONE = {"INUND_FREQ": None}
NO_S1 = {
    "resolution_factor": 1.0,
    "source_agreement": 0.8,
    "record_completeness": 1.0,
    "s1_seasons_observed": 0,
    "missing_indicators": 1,
}

CASES = [
    case("all-zero-maize", "maize", pcts(FLOOD, 0), pcts(DROUGHT, 0), pcts(HEAT, 0)),
    case("all-max-maize", "maize", pcts(FLOOD, 100), pcts(DROUGHT, 100), pcts(HEAT, 100)),
    case("all-median-rice", "rice", pcts(FLOOD, 50), pcts(DROUGHT, 50), pcts(HEAT, 50)),
    case("band-edge-24", "sorghum", pcts(FLOOD, 24), pcts(DROUGHT, 24), pcts(HEAT, 24)),
    case("band-edge-25", "sorghum", pcts(FLOOD, 25), pcts(DROUGHT, 25), pcts(HEAT, 25)),
    case("band-edge-49", "cassava", pcts(FLOOD, 49.4), pcts(DROUGHT, 49.4), pcts(HEAT, 49.4)),
    case("band-edge-74", "yam", pcts(FLOOD, 74.4), pcts(DROUGHT, 74.4), pcts(HEAT, 74.4)),
    case("floor-flood-extreme", "maize", pcts(FLOOD, 95), pcts(DROUGHT, 10), pcts(HEAT, 10)),
    case("floor-drought-extreme", "rice", pcts(FLOOD, 5), pcts(DROUGHT, 92), pcts(HEAT, 8)),
    case("floor-heat-extreme", "cowpea", pcts(FLOOD, 10), pcts(DROUGHT, 10), pcts(HEAT, 96)),
    case("tie-flood-drought", "maize", pcts(FLOOD, 60), pcts(DROUGHT, 60), pcts(HEAT, 30)),
    case("tie-drought-heat", "sorghum", pcts(FLOOD, 30), pcts(DROUGHT, 70), pcts(HEAT, 70)),
    case(
        "no-sentinel1-maize",
        "maize",
        pcts(FLOOD, 70, **S1_NONE),
        pcts(DROUGHT, 40),
        pcts(HEAT, 40),
        parts=NO_S1,
    ),
    case(
        "no-sentinel1-low-confidence",
        "cassava",
        pcts(FLOOD, 20, **S1_NONE),
        pcts(DROUGHT, 20),
        pcts(HEAT, 20),
        parts={
            "resolution_factor": 0.4,
            "source_agreement": 0.0,
            "record_completeness": 0.7,
            "s1_seasons_observed": 0,
            "missing_indicators": 2,
        },
    ),
    case(
        "flood-only-hand-and-rain",
        "rice",
        pcts(FLOOD, 80, INUND_FREQ=None, DIST_RIVER=None, GSW_OCC_500M=None),
        pcts(DROUGHT, 30),
        pcts(HEAT, 30),
        parts={**NO_S1, "missing_indicators": 3},
    ),
    case(
        "trend-significant",
        "maize",
        pcts(FLOOD, 40),
        pcts(DROUGHT, 40, RAIN_TREND=100),
        pcts(HEAT, 40, HEAT_TREND=100),
        trend_p={"RAIN_TREND": 0.02, "HEAT_TREND": 0.02},
    ),
    case(
        "trend-not-significant",
        "maize",
        pcts(FLOOD, 40),
        pcts(DROUGHT, 40, RAIN_TREND=100),
        pcts(HEAT, 40, HEAT_TREND=100),
        trend_p={"RAIN_TREND": 0.5, "HEAT_TREND": 0.10},  # p equal to the limit is not significant
    ),
    case(
        "mixed-north-dry",
        "sorghum",
        pcts(FLOOD, 15),
        pcts(DROUGHT, 85, RAIN_SEASON=95, ONSET_SD=60),
        pcts(HEAT, 75, HEAT_TREND=50),
        state="Kano",
    ),
    case(
        "mixed-floodplain",
        "rice",
        pcts(FLOOD, 80, HAND=98, DIST_RIVER=90, RX5DAY=40),
        pcts(DROUGHT, 20),
        pcts(HEAT, 35),
        state="Kogi",
    ),
    case("band-edge-75", "yam", pcts(FLOOD, 75), pcts(DROUGHT, 75), pcts(HEAT, 75), state="Benue"),
]


def placeholders(code: str) -> dict[str, object]:
    names = {n for _, n, _, _ in string.Formatter().parse(TEMPLATES["en"][code]) if n}
    return dict.fromkeys(names, 1)


def run(case: dict[str, Any]) -> dict[str, Any]:
    cfg = load_config(MODEL_VERSION)
    crop = Crop(case["crop"])
    results = {}
    for hazard in (Hazard.FLOOD, Hazard.DROUGHT, Hazard.HEAT):
        inputs: dict[str, IndicatorInput | None] = {
            code: None
            if p is None
            else IndicatorInput(percentile=p, trend_p_value=case["trend_p"].get(code))
            for code, p in case["percentiles"][hazard.value].items()
        }
        results[hazard] = subscore(hazard, inputs, cfg)
    comp = composite(
        results[Hazard.FLOOD], results[Hazard.DROUGHT], results[Hazard.HEAT], crop, cfg
    )
    conf = confidence(ConfidenceParts(**case["confidence"]), cfg)
    rec = evaluate(
        DEFAULT_RULES,
        RiskFacts(
            composite_score=comp.score,
            flood_score=results[Hazard.FLOOD].score,
            drought_score=results[Hazard.DROUGHT].score,
            heat_score=results[Hazard.HEAT].score,
            risk_level=comp.level,
            confidence_level=conf.level,
            crop_type=crop,
            state=case["state"],
            dominant_hazard=comp.dominant_hazard,
        ),
        DEFAULT_POLICY_VERSION,
    )
    reasons = {}
    for hazard, res in results.items():
        # Template text is not part of the golden contract (copy edits); the codes are.
        picked = {c: placeholders(INDICATOR_REASON[c]) for c in res.percentiles}
        reasons[hazard.value] = [r.code for r in select_reasons(res, picked, cfg)]
    return {
        "hazards": {
            h.value: {"score": r.score, "level": r.level.value} for h, r in results.items()
        },
        "composite": {
            "score": comp.score,
            "level": comp.level.value,
            "dominant_hazard": comp.dominant_hazard.value,
        },
        "confidence": {"score": conf.score, "level": conf.level.value},
        "recommendation": {"code": rec.code, "policy_version": rec.policy_version},
        "reasons": reasons,
    }


def main() -> None:
    cfg = load_config(MODEL_VERSION)
    cases = [{**c, "expected": run(c)} for c in CASES]
    doc = {
        "model_version": cfg.model_version,
        "calendar_version": cfg.calendar_version,
        "policy_version": DEFAULT_POLICY_VERSION,
        "cases": cases,
    }
    OUT.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {len(cases)} cases to {OUT}")


if __name__ == "__main__":
    main()
