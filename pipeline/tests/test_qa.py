import numpy as np
import pytest

from terratrix_pipeline import qa

Q = [float(i) for i in range(101)]


def test_coverage_names_the_gap() -> None:
    r = qa.coverage({"a", "b"}, {("maize", "MAIN", 30): {"a"}})
    assert r.status == "failed"
    assert r.blocking
    assert "1" in r.detail
    assert qa.coverage({"a"}, {("maize", "MAIN", 30): {"a"}}).status == "passed"
    assert qa.coverage({"a"}, {}).status == "failed"


def test_range_rejects_nan_and_out_of_range() -> None:
    assert qa.score_range([0, 50, 100]).status == "passed"
    assert qa.score_range([0, 101]).status == "failed"
    assert qa.score_range([0, float("nan")]).status == "failed"


def test_drift() -> None:
    shifted = [x + 5 for x in Q]  # median 55 vs 50: exactly 10%
    assert qa.drift({"A": Q}, {"A": Q}).status == "passed"
    assert qa.drift({"A": shifted}, {"A": Q}).status == "failed"
    assert qa.drift({"A": shifted}, {"A": Q}, method_change=True).status == "skipped"
    assert qa.drift({"A": Q}, None).status == "skipped"
    # Zero-inflated: previous median 0, scaled by the 10-90 spread (0 to 20 here).
    zero = [0.0] * 60 + [float(i) for i in range(41)]
    up = [0.0] * 59 + [float(i) for i in range(42)]
    assert qa.drift({"Z": up}, {"Z": zero}).status == "passed"
    assert qa.drift({"Z": [1.0] * 101}, {"Z": [0.0] * 101}).status == "failed"


def test_reference_blocking_depends_on_verification() -> None:
    bad = [{"id": "REF-01", "ok": False}, {"id": "REF-02", "ok": True}]
    assert not qa.reference_locations(bad, blocking=False).stops_publish
    assert qa.reference_locations(bad, blocking=True).stops_publish
    assert qa.reference_locations([], blocking=True).status == "skipped"


def test_flood_validation() -> None:
    rng = np.random.default_rng(1)
    hit = rng.normal(60, 5, 30)
    miss = rng.normal(40, 5, 60)
    assert qa.flood_validation(hit, miss).status == "passed"
    assert qa.flood_validation(miss, hit).status == "failed"
    assert qa.flood_validation(hit[:3], miss).status == "skipped"


def test_source_agreement_is_a_warning() -> None:
    r = qa.source_agreement([0.1] * 50 + [0.9] * 50)
    assert r.status == "failed"
    assert not r.blocking
    assert not r.stops_publish


def test_raise_for_blocking_only_on_blocking_failures() -> None:
    ok = qa.GateResult("a", "passed", True)
    warn = qa.GateResult("w", "failed", False, "meh")
    qa.raise_for_blocking([ok, warn, qa.golden_reports()])
    with pytest.raises(qa.QAError, match="range: bad"):
        qa.raise_for_blocking([warn, qa.GateResult("range", "failed", True, "bad")])
