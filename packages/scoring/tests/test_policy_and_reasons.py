import pytest
from pydantic import ValidationError

from terratrix_scoring import (
    ConfidenceLevel,
    Crop,
    Hazard,
    ModelConfig,
    PolicyRuleSet,
    RiskFacts,
    RiskLevel,
    evaluate,
    select_reasons,
    subscore,
)
from terratrix_scoring.policy import DEFAULT_POLICY_VERSION, DEFAULT_RULES
from terratrix_scoring.reasons import TEMPLATES, MissingTemplateVariable
from terratrix_scoring.subscore import IndicatorInput


def facts(score: int, conf: ConfidenceLevel = ConfidenceLevel.HIGH, **kw: object) -> RiskFacts:
    base: dict[str, object] = dict(
        composite_score=score,
        flood_score=score,
        drought_score=score,
        heat_score=score,
        risk_level=RiskLevel.HIGH,
        confidence_level=conf,
        crop_type=Crop.MAIZE,
        state="Niger",
        dominant_hazard=Hazard.FLOOD,
    )
    base.update(kw)
    return RiskFacts.model_validate(base)


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (0, "STANDARD_TERMS"),
        (24, "STANDARD_TERMS"),
        (25, "STANDARD_TERMS_MONITOR"),
        (49, "STANDARD_TERMS_MONITOR"),
        (50, "REQUIRE_INSURANCE_OR_REDUCED_LTV"),
        (74, "REQUIRE_INSURANCE_OR_REDUCED_LTV"),
        (75, "MANUAL_REVIEW"),
        (100, "MANUAL_REVIEW"),
    ],
)
def test_default_rules_match_trd(score: int, expected: str) -> None:
    rec = evaluate(DEFAULT_RULES, facts(score), DEFAULT_POLICY_VERSION)
    assert rec.code == expected
    assert rec.policy_version == DEFAULT_POLICY_VERSION
    assert "lender remains responsible" in rec.disclaimer


def test_low_confidence_overrides_band() -> None:
    rec = evaluate(DEFAULT_RULES, facts(10, ConfidenceLevel.LOW), DEFAULT_POLICY_VERSION)
    assert rec.code == "MANUAL_REVIEW"
    assert "low data confidence" in rec.label


def test_tenant_rules_change_recommendation_not_facts() -> None:
    strict = PolicyRuleSet.model_validate(
        {
            "version": 2,
            "rules": [
                {
                    "when": {
                        "composite_score": {"gte": 40},
                        "crop_type": {"in": ["maize", "rice"]},
                    },
                    "then": {"code": "DECLINE_REFER", "label": "Refer to credit committee"},
                },
                {"when": {}, "then": {"code": "STANDARD_TERMS", "label": "Standard terms"}},
            ],
        }
    )
    f = facts(45)
    assert evaluate(strict, f, "org_policy_v2").code == "DECLINE_REFER"
    assert evaluate(DEFAULT_RULES, f, "d").code == "STANDARD_TERMS_MONITOR"
    assert f.composite_score == 45  # facts are frozen; policy cannot touch the score
    assert evaluate(strict, facts(45, crop_type=Crop.YAM), "v2").code == "STANDARD_TERMS"


def test_season_adjusted_score_used_only_when_enabled() -> None:
    rules = PolicyRuleSet.model_validate(
        {
            "version": 1,
            "use_season_adjusted_score": True,
            "rules": [
                {
                    "when": {"composite_score": {"gte": 75}},
                    "then": {"code": "MANUAL_REVIEW", "label": "Review"},
                },
                {"when": {}, "then": {"code": "OK", "label": "OK"}},
            ],
        }
    )
    assert evaluate(rules, facts(70, season_adjusted_score=78), "v").code == "MANUAL_REVIEW"
    assert evaluate(rules, facts(70), "v").code == "OK"  # no outlook -> baseline used


@pytest.mark.parametrize(
    "bad",
    [
        {
            "version": 1,
            "rules": [
                {"when": {"composite_score": {"gte": 50}}, "then": {"code": "X_Y", "label": "x"}}
            ],
        },  # no catch-all
        {
            "version": 1,
            "rules": [{"when": {"bvn": {"eq": "1"}}, "then": {"code": "X_Y", "label": "x"}}],
        },  # non-whitelisted
        {"version": 1, "rules": [{"when": {}, "then": {"code": "lower", "label": "x"}}]},
        {
            "version": 1,
            "rules": [{"when": {"composite_score": {}}, "then": {"code": "X_Y", "label": "x"}}],
        },  # empty condition
        {"version": 1, "rules": []},
    ],
)
def test_invalid_rule_sets_rejected(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        PolicyRuleSet.model_validate(bad)


# --- Reasons --------------------------------------------------------------


def test_reasons_pick_top_contributors_above_threshold(cfg: ModelConfig) -> None:
    result = subscore(
        Hazard.FLOOD,
        {
            "INUND_FREQ": IndicatorInput(90),
            "HAND": IndicatorInput(88),
            "DIST_RIVER": IndicatorInput(70),
            "GSW_OCC_500M": IndicatorInput(95),
            "RX5DAY": IndicatorInput(40),
        },
        cfg,
    )
    reasons = select_reasons(
        result,
        {"INUND_FREQ": {"n": 3, "m": 7}, "HAND": {"x": 2.4}, "DIST_RIVER": {"d": 1.9}},
        cfg,
    )
    # contributions: INUND 31.5, HAND 26.4, DIST 10.5, GSW 9.5 -> top 3
    assert [r.code for r in reasons] == [
        "FLD_HISTORICAL_INUNDATION",
        "FLD_LOW_HAND",
        "FLD_NEAR_MAJOR_RIVER",
    ]
    assert (
        reasons[0].text
        == "Flooded in 3 of 7 recent peak flood seasons observed by satellite radar."
    )


def test_reasons_none_when_low(cfg: ModelConfig) -> None:
    result = subscore(Hazard.HEAT, {"HEAT_DAYS": IndicatorInput(30)}, cfg)
    assert select_reasons(result, {}, cfg) == []


def test_reasons_fail_loudly_on_missing_template_values(cfg: ModelConfig) -> None:
    result = subscore(Hazard.FLOOD, {"HAND": IndicatorInput(90)}, cfg)
    with pytest.raises(MissingTemplateVariable, match="FLD_LOW_HAND"):
        select_reasons(result, {}, cfg)


def test_every_indicator_has_an_english_template(cfg: ModelConfig) -> None:
    from terratrix_scoring.reasons import INDICATOR_REASON

    indicators = {n for weights in cfg.subscores.values() for n in weights}
    assert indicators == set(INDICATOR_REASON)
    assert set(INDICATOR_REASON.values()) <= set(TEMPLATES["en"])
