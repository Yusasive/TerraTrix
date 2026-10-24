"""Format checks for pipeline/qa/reference_locations.csv (M0-D6)."""

import csv
from collections import Counter
from pathlib import Path

import pytest

from terratrix_scoring import Crop, PlantingBucket, RiskLevel, Zone, load_config

CSV_PATH = Path(__file__).resolve().parents[1] / "qa" / "reference_locations.csv"
HAZARDS = ("flood", "drought", "heat")
# Nigeria's bounding box with a small margin.
LAT_RANGE = (4.0, 14.0)
LON_RANGE = (2.6, 14.8)


@pytest.fixture(scope="module")
def rows() -> list[dict[str, str]]:
    with CSV_PATH.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def test_fifty_unique_points(rows: list[dict[str, str]]) -> None:
    assert len(rows) == 50
    ids = [r["id"] for r in rows]
    assert len(set(ids)) == len(ids)
    assert all(i.startswith("REF-") for i in ids)
    coords = Counter((r["latitude"], r["longitude"]) for r in rows)
    assert coords.most_common(1)[0][1] == 1


def test_values_are_valid(rows: list[dict[str, str]]) -> None:
    windows = load_config("1.0").historical_years_allowed
    for r in rows:
        where = r["id"]
        assert LAT_RANGE[0] <= float(r["latitude"]) <= LAT_RANGE[1], where
        assert LON_RANGE[0] <= float(r["longitude"]) <= LON_RANGE[1], where
        assert Zone(r["expected_zone"]), where
        assert Crop(r["crop"]), where
        assert PlantingBucket(r["bucket"]), where
        assert int(r["hist_window"]) in windows, where
        assert r["coord_quality"] in {"town", "area"}, where
        assert r["status"] in {"draft", "verified"}, where
        assert r["rationale"], where
        expectations = [r[h] for h in HAZARDS if r[h]]
        assert expectations, f"{where} has no expectation"
        for value in expectations:
            bands = [RiskLevel(b) for b in value.split("|")]
            assert len(bands) < len(RiskLevel), f"{where}: '{value}' accepts every band"


def test_coverage(rows: list[dict[str, str]]) -> None:
    for hazard in HAZARDS:
        assert sum(1 for r in rows if r[hazard]) >= 10, hazard
    assert {r["expected_zone"] for r in rows} == set(Zone)
    # Appendix D points
    names = {r["name"] for r in rows}
    for name in (
        "Lokoja confluence floodplain",
        "Makurdi riverside",
        "Northern Sokoto (Illela)",
        "Maiduguri environs",
        "Jos Plateau",
        "Ondo cocoa belt (Idanre)",
    ):
        assert name in names
