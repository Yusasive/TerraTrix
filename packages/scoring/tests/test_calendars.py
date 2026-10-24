import copy
from datetime import date
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from terratrix_scoring import (
    Calendars,
    Crop,
    PlantingBucket,
    SeasonOutOfRangeError,
    Zone,
    load_calendars,
    load_config,
    resolve_bucket,
    season_window,
)
from terratrix_scoring.calendars import ZoneGroup, parse_calendars

RAW = yaml.safe_load(
    (Path(__file__).resolve().parents[1] / "configs" / "calendars" / "v1.0.yaml").read_text(
        encoding="utf-8"
    )
)


@pytest.fixture(scope="module")
def cal() -> Calendars:
    return load_calendars("1.0")


def test_packaged_calendars_load(cal: Calendars) -> None:
    assert cal.calendar_version == load_config("1.0").calendar_version
    assert set(cal.crops) == set(Crop)
    assert cal.group_of(Zone.SUDAN_SAVANNA) is ZoneGroup.NORTH
    assert cal.crops[Crop.MAIZE].heat_threshold_c == 35


def test_every_crop_and_zone_has_a_main_window(cal: Calendars) -> None:
    for crop in Crop:
        for zone in Zone:
            w = season_window(cal, crop, zone, PlantingBucket.MAIN, 2024)
            assert w.start <= w.stage_start <= w.stage_end <= w.end


def test_atypical_combinations_flagged(cal: Calendars) -> None:
    atypical = {
        (crop, group)
        for crop, ccal in cal.crops.items()
        for group, gcal in ccal.groups.items()
        if not gcal.typical
    }
    # Appendix B: sorghum "not primary" in the south; cassava and yam "limited" in the north.
    assert atypical == {
        (Crop.SORGHUM, ZoneGroup.SOUTH),
        (Crop.CASSAVA, ZoneGroup.NORTH),
        (Crop.YAM, ZoneGroup.NORTH),
    }


# --- windows -----------------------------------------------------------------------


def test_maize_north_main_window(cal: Calendars) -> None:
    w = season_window(cal, Crop.MAIZE, Zone.SUDAN_SAVANNA, PlantingBucket.MAIN, 2024)
    # 15 Jun + 120 days; flowering 55..75 days after planting.
    assert (w.start, w.end) == (date(2024, 6, 15), date(2024, 10, 12))
    assert w.days == 120
    assert (w.stage_start, w.stage_end) == (date(2024, 8, 9), date(2024, 8, 29))
    assert w.typical


def test_bucket_with_own_length(cal: Calendars) -> None:
    w = season_window(cal, Crop.MAIZE, Zone.HUMID_FOREST, PlantingBucket.SECOND, 2024)
    assert (w.start, w.days) == (date(2024, 8, 15), 100)


def test_cassava_window_crosses_into_next_year(cal: Calendars) -> None:
    w = season_window(cal, Crop.CASSAVA, Zone.DERIVED_SAVANNA, PlantingBucket.LATE, 2024)
    assert w.start == date(2024, 5, 1)
    assert w.end == date(2024, 10, 27)


def test_onset_moves_first_season_buckets(cal: Calendars) -> None:
    # Maize MAIN in the north is 15 Jun. Rains start 25 Jun -> every first-season bucket +10 days.
    onset = date(2024, 6, 25)
    main = season_window(cal, Crop.MAIZE, Zone.SAHEL, PlantingBucket.MAIN, 2024, onset=onset)
    early = season_window(cal, Crop.MAIZE, Zone.SAHEL, PlantingBucket.EARLY, 2024, onset=onset)
    assert main.start == date(2024, 6, 25)
    assert early.start == date(2024, 5, 25)


def test_onset_shift_is_limited(cal: Calendars) -> None:
    w = season_window(
        cal, Crop.MAIZE, Zone.SAHEL, PlantingBucket.MAIN, 2024, onset=date(2024, 8, 20)
    )
    assert w.start == date(2024, 7, 15)  # 15 Jun + 30 days, not the 66-day shift


def test_onset_does_not_move_second_season(cal: Calendars) -> None:
    w = season_window(
        cal, Crop.MAIZE, Zone.HUMID_FOREST, PlantingBucket.SECOND, 2024, onset=date(2024, 4, 1)
    )
    assert w.start == date(2024, 8, 15)


def test_missing_bucket(cal: Calendars) -> None:
    with pytest.raises(KeyError, match="SECOND"):
        season_window(cal, Crop.MAIZE, Zone.SUDAN_SAVANNA, PlantingBucket.SECOND, 2024)


# --- season_start -> bucket ----------------------------------------------------------


@pytest.mark.parametrize(
    ("requested", "bucket", "nominal"),
    [
        (date(2027, 6, 15), PlantingBucket.MAIN, date(2027, 6, 15)),
        (date(2027, 6, 1), PlantingBucket.MAIN, date(2027, 6, 15)),  # 14 days vs 17 from EARLY
        (date(2027, 5, 30), PlantingBucket.EARLY, date(2027, 5, 15)),  # 15 days vs 16 from MAIN
        (date(2027, 6, 30), PlantingBucket.MAIN, date(2027, 6, 15)),  # tie (15 vs 15) -> earlier
        (date(2027, 8, 14), PlantingBucket.LATE, date(2027, 7, 15)),  # 30 days: still allowed
        (date(2027, 4, 15), PlantingBucket.EARLY, date(2027, 5, 15)),
    ],
)
def test_resolve_bucket_maize_north(
    cal: Calendars, requested: date, bucket: PlantingBucket, nominal: date
) -> None:
    match = resolve_bucket(cal, Crop.MAIZE, Zone.SUDAN_SAVANNA, requested)
    assert (match.bucket, match.nominal_start) == (bucket, nominal)


def test_resolve_bucket_rejects_far_dates(cal: Calendars) -> None:
    with pytest.raises(SeasonOutOfRangeError, match="within 30 days") as err:
        resolve_bucket(cal, Crop.MAIZE, Zone.SUDAN_SAVANNA, date(2027, 8, 15))  # 31 days after LATE
    assert err.value.allowed == {
        PlantingBucket.EARLY: "05-15",
        PlantingBucket.MAIN: "06-15",
        PlantingBucket.LATE: "07-15",
    }


def test_resolve_bucket_across_new_year(cal: Calendars) -> None:
    # Maize EARLY in the south is 15 Feb; 20 Jan is 26 days before it.
    match = resolve_bucket(cal, Crop.MAIZE, Zone.HUMID_FOREST, date(2027, 1, 20))
    assert (match.bucket, match.nominal_start) == (PlantingBucket.EARLY, date(2027, 2, 15))


def test_resolve_bucket_second_season(cal: Calendars) -> None:
    match = resolve_bucket(cal, Crop.MAIZE, Zone.DERIVED_SAVANNA, date(2027, 9, 1))
    assert match.bucket is PlantingBucket.SECOND


# --- validation ----------------------------------------------------------------------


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
        (["crops", "maize", "groups", "NORTH", "buckets", "MAIN", "start"], "02-30", "valid MM-DD"),
        (["crops", "maize", "groups", "NORTH", "buckets", "MAIN", "start"], "6-15", "valid MM-DD"),
        (
            ["crops", "maize", "groups", "NORTH", "buckets", "LATE", "start"],
            "06-01",
            "EARLY < MAIN < LATE",
        ),
        (
            ["crops", "maize", "groups", "NORTH", "buckets", "LATE", "start"],
            "09-15",
            "more than 60 days",
        ),
        (["crops", "maize", "groups", "NORTH", "days"], 70, "sensitive stage ends after"),
        (["crops", "maize", "sensitive_stage", "end_day"], 50, "end_day must be >= start_day"),
        (["zone_groups", "SOUTH", "zones"], ["HUMID_FOREST"], "exactly one zone group"),
    ],
)
def test_invalid_calendars_rejected(path: list[str], value: object, message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        parse_calendars(_mutated(path, value))


def test_main_bucket_required() -> None:
    raw = copy.deepcopy(RAW)
    del raw["crops"]["rice"]["groups"]["MIDDLE"]["buckets"]["MAIN"]
    with pytest.raises(ValidationError, match="MAIN bucket"):
        parse_calendars(raw)


def test_every_crop_required() -> None:
    raw = copy.deepcopy(RAW)
    del raw["crops"]["cowpea"]
    with pytest.raises(ValidationError, match="cowpea"):
        parse_calendars(raw)
