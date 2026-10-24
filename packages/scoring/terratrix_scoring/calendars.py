"""Crop calendars: zones, planting buckets and growing windows (configs/calendars/vX.Y.yaml).

The pipeline uses `season_window` to cut each year's growing window and sensitive
stage out of the daily series; the API uses `resolve_bucket` to map a requested
`season_start` to a precomputed planting bucket (ADR-004).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from functools import cache
from itertools import pairwise
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from terratrix_scoring.config import packaged_text
from terratrix_scoring.types import Crop


class Zone(StrEnum):
    """Agro-ecological zones (TRD Appendix B)."""

    HUMID_FOREST = "HUMID_FOREST"
    DERIVED_SAVANNA = "DERIVED_SAVANNA"
    SOUTHERN_GUINEA_SAVANNA = "SOUTHERN_GUINEA_SAVANNA"
    NORTHERN_GUINEA_SAVANNA = "NORTHERN_GUINEA_SAVANNA"
    SUDAN_SAVANNA = "SUDAN_SAVANNA"
    SAHEL = "SAHEL"


# Driest to wettest: the order of the growing-period (LGP) bands.
ZONES_DRY_TO_WET: tuple[Zone, ...] = (
    Zone.SAHEL,
    Zone.SUDAN_SAVANNA,
    Zone.NORTHERN_GUINEA_SAVANNA,
    Zone.SOUTHERN_GUINEA_SAVANNA,
    Zone.DERIVED_SAVANNA,
    Zone.HUMID_FOREST,
)


class ZoneGroup(StrEnum):
    """The three calendar columns of Appendix B."""

    SOUTH = "SOUTH"
    MIDDLE = "MIDDLE"
    NORTH = "NORTH"


class PlantingBucket(StrEnum):
    EARLY = "EARLY"
    MAIN = "MAIN"
    LATE = "LATE"
    SECOND = "SECOND"


# The first-season buckets, in calendar order. SECOND is a separate season.
_FIRST_SEASON = (PlantingBucket.EARLY, PlantingBucket.MAIN, PlantingBucket.LATE)


def _day_in(year: int, month_day: str) -> date:
    month, day = (int(part) for part in month_day.split("-"))
    return date(year, month, day)


def _check_month_day(value: str) -> str:
    try:
        valid = len(value) == 5 and value[2] == "-" and bool(_day_in(2001, value))
    except ValueError:
        valid = False  # 2001 is not a leap year, so 02-29 is rejected too
    if not valid:
        raise ValueError(f"{value!r} is not a valid MM-DD date")
    return value


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class OnsetRule(_Frozen):
    rain_mm: float = Field(gt=0)
    rain_days: int = Field(ge=1)
    lookahead_days: int = Field(ge=1)
    max_dry_days: int = Field(ge=1)


class AezRule(_Frozen):
    """How grid cells get an agro-ecological zone (see terratrix_scoring.aez)."""

    method: str
    smoothing_days: int = Field(ge=1)
    growing_day_mm: float = Field(gt=0)
    carryover_days: int = Field(ge=0)
    lgp_min_days: dict[Zone, int]

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.method != "rainfall_lgp":
            raise ValueError("aez_rule.method must be rainfall_lgp")
        if self.smoothing_days % 2 == 0:
            raise ValueError("aez_rule.smoothing_days must be odd")
        if set(self.lgp_min_days) != set(Zone):
            raise ValueError("aez_rule.lgp_min_days must define every zone")
        mins = [self.lgp_min_days[z] for z in ZONES_DRY_TO_WET]
        if mins[0] != 0 or any(b <= a for a, b in pairwise(mins)):
            raise ValueError("aez_rule.lgp_min_days must start at 0 for SAHEL and increase")
        return self


class ZoneGroupSpec(_Frozen):
    zones: tuple[Zone, ...]
    onset_search_start: str
    onset_search_days: int = Field(ge=1, le=184)

    @field_validator("onset_search_start")
    @classmethod
    def _month_day(cls, value: str) -> str:
        return _check_month_day(value)


class SensitiveStage(_Frozen):
    name: str
    start_day: int = Field(ge=0)
    end_day: int = Field(ge=0)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.end_day < self.start_day:
            raise ValueError("sensitive_stage end_day must be >= start_day")
        return self


class BucketSpec(_Frozen):
    start: str
    days: int | None = Field(default=None, ge=30, le=366)

    @field_validator("start")
    @classmethod
    def _month_day(cls, value: str) -> str:
        return _check_month_day(value)


class GroupCalendar(_Frozen):
    days: int = Field(ge=30, le=366)
    typical: bool = True
    buckets: dict[PlantingBucket, BucketSpec]


class CropCalendar(_Frozen):
    heat_threshold_c: float = Field(ge=20, le=50)
    sensitive_stage: SensitiveStage
    groups: dict[ZoneGroup, GroupCalendar]


class Calendars(_Frozen):
    calendar_version: str
    bucket_match_days: int = Field(ge=1)
    max_onset_shift_days: int = Field(ge=0)
    onset: OnsetRule
    aez_rule: AezRule
    zone_groups: dict[ZoneGroup, ZoneGroupSpec]
    crops: dict[Crop, CropCalendar]

    @model_validator(mode="after")
    def _check(self) -> Self:
        if set(self.zone_groups) != set(ZoneGroup):
            raise ValueError(f"zone_groups must define exactly {sorted(ZoneGroup)}")
        listed = [z for spec in self.zone_groups.values() for z in spec.zones]
        if sorted(listed) != sorted(Zone):
            raise ValueError("every zone must belong to exactly one zone group")

        missing = set(Crop) - set(self.crops)
        if missing:
            raise ValueError(f"crops missing: {sorted(missing)}")

        for crop, cal in self.crops.items():
            if set(cal.groups) != set(ZoneGroup):
                raise ValueError(f"crops.{crop} must define every zone group")
            for group, gcal in cal.groups.items():
                where = f"crops.{crop}.{group}"
                if PlantingBucket.MAIN not in gcal.buckets:
                    raise ValueError(f"{where} must define a MAIN bucket")
                for bucket, spec in gcal.buckets.items():
                    if cal.sensitive_stage.end_day >= (spec.days or gcal.days):
                        raise ValueError(f"{where}.{bucket}: sensitive stage ends after the season")
                # First-season buckets in order, with no gap a request could fall into.
                starts = [
                    _day_in(2001, gcal.buckets[b].start) for b in _FIRST_SEASON if b in gcal.buckets
                ]
                for earlier, later in pairwise(starts):
                    gap = (later - earlier).days
                    if gap <= 0:
                        raise ValueError(f"{where}: buckets must run EARLY < MAIN < LATE")
                    if gap > 2 * self.bucket_match_days:
                        raise ValueError(
                            f"{where}: buckets more than {2 * self.bucket_match_days} days apart"
                        )
        return self

    def group_of(self, zone: Zone) -> ZoneGroup:
        for group, spec in self.zone_groups.items():
            if zone in spec.zones:
                return group
        raise KeyError(zone)

    def calendar_for(self, crop: Crop, zone: Zone) -> GroupCalendar:
        return self.crops[crop].groups[self.group_of(zone)]


@dataclass(frozen=True)
class SeasonWindow:
    """One year's growing window and sensitive stage. All dates inclusive."""

    crop: Crop
    zone: Zone
    bucket: PlantingBucket
    typical: bool
    start: date
    end: date
    stage_start: date
    stage_end: date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


def season_window(
    cal: Calendars,
    crop: Crop,
    zone: Zone,
    bucket: PlantingBucket,
    year: int,
    *,
    onset: date | None = None,
) -> SeasonWindow:
    """Growing window for planting `year`, anchored on that year's onset when known.

    With an onset, first-season buckets move by (onset - nominal MAIN start),
    limited to +/- max_onset_shift_days, so EARLY/MAIN/LATE keep their spacing.
    SECOND is not moved by the first season's onset.
    """
    gcal = cal.calendar_for(crop, zone)
    spec = gcal.buckets.get(bucket)
    if spec is None:
        raise KeyError(f"{crop} in {zone} has no {bucket} bucket")

    start = _day_in(year, spec.start)
    if onset is not None and bucket is not PlantingBucket.SECOND:
        shift = (onset - _day_in(year, gcal.buckets[PlantingBucket.MAIN].start)).days
        limit = cal.max_onset_shift_days
        start += timedelta(days=max(-limit, min(limit, shift)))

    stage = cal.crops[crop].sensitive_stage
    return SeasonWindow(
        crop=crop,
        zone=zone,
        bucket=bucket,
        typical=gcal.typical,
        start=start,
        end=start + timedelta(days=(spec.days or gcal.days) - 1),
        stage_start=start + timedelta(days=stage.start_day),
        stage_end=start + timedelta(days=stage.end_day),
    )


class SeasonOutOfRangeError(ValueError):
    """season_start is too far from every planting bucket (API returns 422)."""

    def __init__(self, crop: Crop, zone: Zone, allowed: dict[PlantingBucket, str], match_days: int):
        self.allowed = allowed
        windows = ", ".join(f"{b} {start}" for b, start in allowed.items())
        super().__init__(
            f"season_start must be within {match_days} days of a planting date for "
            f"{crop} in {zone}: {windows}"
        )


@dataclass(frozen=True)
class BucketMatch:
    bucket: PlantingBucket
    nominal_start: date
    """The bucket's nominal planting date nearest to the request (its year included)."""


def resolve_bucket(cal: Calendars, crop: Crop, zone: Zone, season_start: date) -> BucketMatch:
    """Map a requested season_start to the nearest planting bucket (ADR-004).

    Ties go to the earlier bucket in calendar order. Dates near the new year are
    compared against the previous and next year's buckets too.
    """
    gcal = cal.calendar_for(crop, zone)
    best: BucketMatch | None = None
    best_distance = cal.bucket_match_days + 1
    for bucket in PlantingBucket:
        spec = gcal.buckets.get(bucket)
        if spec is None:
            continue
        for year in (season_start.year - 1, season_start.year, season_start.year + 1):
            candidate = _day_in(year, spec.start)
            distance = abs((candidate - season_start).days)
            if distance < best_distance:
                best, best_distance = BucketMatch(bucket, candidate), distance
    if best is None:
        allowed = {b: s.start for b, s in gcal.buckets.items()}
        raise SeasonOutOfRangeError(crop, zone, allowed, cal.bucket_match_days)
    return best


def parse_calendars(raw: dict[str, object]) -> Calendars:
    return Calendars.model_validate(raw)


@cache
def load_calendars(version: str = "1.0") -> Calendars:
    """Load and validate packaged crop calendars (cached per version)."""
    return parse_calendars(yaml.safe_load(packaged_text(f"calendars/v{version}.yaml")))
