import copy
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from terratrix_scoring import Crop, Hazard, ModelConfig, RiskLevel
from terratrix_scoring.config import parse_config

RAW = yaml.safe_load(
    (Path(__file__).resolve().parents[1] / "configs" / "v1.0.yaml").read_text(encoding="utf-8")
)


def test_packaged_config_loads(cfg: ModelConfig) -> None:
    assert cfg.model_version == "1.0"
    assert set(cfg.composite.crop_weights) == set(Crop)
    assert cfg.bands[RiskLevel.EXTREME] == (75, 100)
    assert cfg.hazard_of("HAND") is Hazard.FLOOD


def _mutated(path: list[str], value: object) -> dict[str, object]:
    raw = copy.deepcopy(RAW)
    node = raw
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return raw


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (["subscores", "flood", "HAND"], 0.31, "must sum to 1"),
        (["composite", "crop_weights", "maize", "heat"], 0.30, "must sum to 1"),
        (["bands", "HIGH"], [51, 74], "contiguous"),
        (["bands", "EXTREME"], [75, 99], "end at 100"),
        (["inverted"], ["HAND", "NOT_AN_INDICATOR"], "unknown indicators"),
        (["confidence", "medium_threshold"], 0.8, "medium_threshold < high_threshold"),
    ],
)
def test_invalid_configs_are_rejected(path: list[str], value: object, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        parse_config(_mutated(path, value))


def test_missing_crop_rejected() -> None:
    raw = copy.deepcopy(RAW)
    del raw["composite"]["crop_weights"]["yam"]
    with pytest.raises(ValidationError, match="missing crops"):
        parse_config(raw)


def test_unknown_keys_rejected() -> None:
    raw = copy.deepcopy(RAW)
    raw["surprise"] = 1
    with pytest.raises(ValidationError):
        parse_config(raw)


def test_config_is_immutable(cfg: ModelConfig) -> None:
    with pytest.raises(ValidationError):
        cfg.model_version = "9.9"  # type: ignore[misc]
