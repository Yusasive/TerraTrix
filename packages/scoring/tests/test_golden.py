"""Golden reports: stored cases re-scored must give identical results (ARCHITECTURE §8.8).

If this fails after a deliberate model, policy or config change, regenerate with
tests/golden/regenerate.py and review the diff of cases.json: each changed number is a
changed customer report. If it fails without such a change, the scoring code regressed.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from terratrix_scoring import ModelConfig
from terratrix_scoring.policy import DEFAULT_POLICY_VERSION

from .golden.regenerate import run

DOC = json.loads((Path(__file__).parent / "golden" / "cases.json").read_text(encoding="utf-8"))


def test_fixture_versions_match(cfg: ModelConfig) -> None:
    assert DOC["model_version"] == cfg.model_version
    assert DOC["calendar_version"] == cfg.calendar_version
    assert DOC["policy_version"] == DEFAULT_POLICY_VERSION


def test_there_are_twenty_distinct_cases() -> None:
    names = [c["name"] for c in DOC["cases"]]
    assert len(names) == 20
    assert len(set(names)) == 20


def test_cases_cover_every_crop_band_and_recommendation() -> None:
    expected = [c["expected"] for c in DOC["cases"]]
    assert {c["crop"] for c in DOC["cases"]} == {
        "maize",
        "rice",
        "sorghum",
        "cassava",
        "yam",
        "cowpea",
    }
    assert {e["composite"]["level"] for e in expected} == {"LOW", "MODERATE", "HIGH", "EXTREME"}
    assert {e["recommendation"]["code"] for e in expected} == {
        "STANDARD_TERMS",
        "STANDARD_TERMS_MONITOR",
        "REQUIRE_INSURANCE_OR_REDUCED_LTV",
        "MANUAL_REVIEW",
    }
    assert {e["composite"]["dominant_hazard"] for e in expected} == {"flood", "drought", "heat"}


@pytest.mark.parametrize("case", DOC["cases"], ids=lambda c: c["name"])
def test_golden_case(case: dict[str, Any]) -> None:
    assert run(case) == case["expected"]
