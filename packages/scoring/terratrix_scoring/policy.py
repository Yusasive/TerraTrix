"""Tenant policy rules (TRD §18.11, ARCHITECTURE §7.6, ADR-016).

Recommendations are NOT part of the model: they never change a score. Rules are an
ordered list of conditions on whitelisted fields; the first match wins. The rule
set must end with a catch-all so every report gets a recommendation.
"""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from terratrix_scoring.types import ConfidenceLevel, Crop, Hazard, RiskLevel

DISCLAIMER = "Decision support only. The lender remains responsible for the credit decision."

NumericField = Literal[
    "composite_score", "season_adjusted_score", "flood_score", "drought_score", "heat_score"
]
CategoricalField = Literal[
    "risk_level", "confidence_level", "crop_type", "state", "dominant_hazard"
]


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class NumericCondition(_Frozen):
    eq: float | None = None
    gte: float | None = None
    lt: float | None = None

    @model_validator(mode="after")
    def _one_operator_at_least(self) -> Self:
        if self.eq is None and self.gte is None and self.lt is None:
            raise ValueError("numeric condition needs at least one of eq, gte, lt")
        return self

    def matches(self, value: float) -> bool:
        return (
            (self.eq is None or value == self.eq)
            and (self.gte is None or value >= self.gte)
            and (self.lt is None or value < self.lt)
        )


class CategoricalCondition(_Frozen):
    eq: str | None = None
    in_: Annotated[tuple[str, ...] | None, Field(alias="in")] = None

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    @model_validator(mode="after")
    def _exactly_one_operator(self) -> Self:
        if (self.eq is None) == (self.in_ is None):
            raise ValueError("categorical condition needs exactly one of eq, in")
        return self

    def matches(self, value: str) -> bool:
        return value == self.eq if self.eq is not None else value in (self.in_ or ())


class When(_Frozen):
    composite_score: NumericCondition | None = None
    season_adjusted_score: NumericCondition | None = None
    flood_score: NumericCondition | None = None
    drought_score: NumericCondition | None = None
    heat_score: NumericCondition | None = None
    risk_level: CategoricalCondition | None = None
    confidence_level: CategoricalCondition | None = None
    crop_type: CategoricalCondition | None = None
    state: CategoricalCondition | None = None
    dominant_hazard: CategoricalCondition | None = None

    def is_catch_all(self) -> bool:
        return all(getattr(self, name) is None for name in type(self).model_fields)


class Then(_Frozen):
    code: str = Field(pattern=r"^[A-Z][A-Z0-9_]{1,63}$")
    label: str = Field(min_length=1, max_length=120)


class Rule(_Frozen):
    when: When
    then: Then


class PolicyRuleSet(_Frozen):
    version: int = Field(ge=1)
    use_season_adjusted_score: bool = False
    rules: tuple[Rule, ...] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def _ends_with_catch_all(self) -> Self:
        if not self.rules[-1].when.is_catch_all():
            raise ValueError("the last rule must be a catch-all (empty 'when')")
        return self


class RiskFacts(_Frozen):
    """The fields a policy rule may look at. Built from a finished score."""

    composite_score: int
    season_adjusted_score: int | None = None
    flood_score: int
    drought_score: int
    heat_score: int
    risk_level: RiskLevel
    confidence_level: ConfidenceLevel
    crop_type: Crop
    state: str
    dominant_hazard: Hazard


class Recommendation(_Frozen):
    code: str
    label: str
    policy_version: str
    disclaimer: str = DISCLAIMER


def _field_value(facts: RiskFacts, name: str, use_adjusted: bool) -> float | str | None:
    if name == "composite_score" and use_adjusted and facts.season_adjusted_score is not None:
        return facts.season_adjusted_score
    value: object = getattr(facts, name)
    if value is None or isinstance(value, int | float | str):
        # StrEnum members are str, so enums compare by their value.
        return value
    raise TypeError(f"unsupported policy field type for {name}: {type(value).__name__}")


def _rule_matches(rule: Rule, facts: RiskFacts, use_adjusted: bool) -> bool:
    for name in type(rule.when).model_fields:
        cond = getattr(rule.when, name)
        if cond is None:
            continue
        value = _field_value(facts, name, use_adjusted)
        if value is None:  # e.g. season_adjusted_score when no outlook requested
            return False
        if isinstance(cond, NumericCondition):
            if not isinstance(value, int | float) or not cond.matches(value):
                return False
        elif not cond.matches(str(value)):
            return False
    return True


def evaluate(rules: PolicyRuleSet, facts: RiskFacts, policy_version: str) -> Recommendation:
    for rule in rules.rules:
        if _rule_matches(rule, facts, rules.use_season_adjusted_score):
            return Recommendation(
                code=rule.then.code, label=rule.then.label, policy_version=policy_version
            )
    raise AssertionError("unreachable: rule set is validated to end with a catch-all")


DEFAULT_RULES = PolicyRuleSet.model_validate(
    {
        "version": 1,
        "rules": [
            {
                "when": {"confidence_level": {"eq": "LOW"}},
                "then": {
                    "code": "MANUAL_REVIEW",
                    "label": "Refer for manual review (low data confidence)",
                },
            },
            {
                "when": {"composite_score": {"gte": 75}},
                "then": {"code": "MANUAL_REVIEW", "label": "Refer for manual review"},
            },
            {
                "when": {"composite_score": {"gte": 50}},
                "then": {
                    "code": "REQUIRE_INSURANCE_OR_REDUCED_LTV",
                    "label": "Require index insurance or reduce loan ratio",
                },
            },
            {
                "when": {"composite_score": {"gte": 25}},
                "then": {
                    "code": "STANDARD_TERMS_MONITOR",
                    "label": "Standard terms, monitor season",
                },
            },
            {"when": {}, "then": {"code": "STANDARD_TERMS", "label": "Standard terms"}},
        ],
    }
)
DEFAULT_POLICY_VERSION = "terratrix_default_v1"
