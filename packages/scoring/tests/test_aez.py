import copy
from pathlib import Path

import numpy as np
import pytest
import yaml
from pydantic import ValidationError

from terratrix_scoring import Zone, load_calendars
from terratrix_scoring.aez import ZONE_ORDER, circular_mean, growing_period_days, zone_index
from terratrix_scoring.calendars import AezRule, parse_calendars

RULE = load_calendars("1.0").aez_rule  # 31-day smoothing, 2.5 mm, +20 days carryover
RAW = yaml.safe_load(
    (Path(__file__).resolve().parents[1] / "configs" / "calendars" / "v1.0.yaml").read_text(
        encoding="utf-8"
    )
)


def _season(wet_days: int, start: int = 100, mm: float = 6.0) -> np.ndarray:
    clim = np.zeros(365)
    clim[start : start + wet_days] = mm
    return clim


def test_circular_mean_wraps_round_the_year() -> None:
    clim = np.zeros(365)
    clim[0] = 3.0
    out = circular_mean(clim, 3)
    assert out[364] == pytest.approx(1.0)  # 31 Dec sees 1 Jan
    assert out[0] == pytest.approx(1.0)
    assert out[1] == pytest.approx(1.0)
    assert out[2] == 0
    with pytest.raises(ValueError, match="odd"):
        circular_mean(clim, 4)


def test_lgp_of_a_box_season() -> None:
    # 6 mm/day for 120 days. The centred 31-day mean reaches 2.5 mm once 13 of the 31 days
    # are wet (13 x 6 / 31 = 2.52), i.e. 3 days before the season starts and 3 days after it
    # ends: 120 + 6 = 126 days, plus 20 carryover days.
    assert growing_period_days(_season(120), RULE) == 146


def test_lgp_season_across_new_year() -> None:
    assert growing_period_days(np.roll(_season(120), 300), RULE) == 146


def test_lgp_limits() -> None:
    assert growing_period_days(np.full(365, 8.0), RULE) == 365  # carryover capped
    assert growing_period_days(np.zeros(365), RULE) == 0  # no carryover without rain
    assert np.isnan(growing_period_days(np.full(365, np.nan), RULE))
    with pytest.raises(ValueError, match="365"):
        growing_period_days(np.zeros(366), RULE)


def test_lgp_vectorized() -> None:
    clims = np.stack([_season(60), _season(120), _season(200)])
    assert list(growing_period_days(clims, RULE)) == [86, 146, 226]


@pytest.mark.parametrize(
    ("lgp", "zone"),
    [
        (0, Zone.SAHEL),
        (90, Zone.SAHEL),
        (91, Zone.SUDAN_SAVANNA),
        (150, Zone.SUDAN_SAVANNA),
        (151, Zone.NORTHERN_GUINEA_SAVANNA),
        (181, Zone.SOUTHERN_GUINEA_SAVANNA),
        (210, Zone.SOUTHERN_GUINEA_SAVANNA),
        (211, Zone.DERIVED_SAVANNA),
        (270, Zone.DERIVED_SAVANNA),
        (271, Zone.HUMID_FOREST),
        (365, Zone.HUMID_FOREST),
    ],
)
def test_zone_bands(lgp: int, zone: Zone) -> None:
    assert ZONE_ORDER[zone_index(lgp, RULE)] is zone


def test_zone_index_missing() -> None:
    assert list(zone_index([np.nan, 100.0], RULE)) == [-1, 1]


def test_rule_validation() -> None:
    raw = copy.deepcopy(RAW)
    raw["aez_rule"]["lgp_min_days"]["DERIVED_SAVANNA"] = 150
    with pytest.raises(ValidationError, match="increase"):
        parse_calendars(raw)
    raw = copy.deepcopy(RAW)
    raw["aez_rule"]["smoothing_days"] = 30
    with pytest.raises(ValidationError, match="odd"):
        parse_calendars(raw)


def test_rule_type() -> None:
    assert isinstance(RULE, AezRule)
