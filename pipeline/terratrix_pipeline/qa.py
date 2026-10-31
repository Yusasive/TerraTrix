"""QA gates for a data version (ARCHITECTURE §8.8, TRD §17.2).

Each gate is a pure function over plain data and returns a `GateResult`. A failed
blocking gate stops the publish; a failed warning gate is recorded in the QA report.
A gate that cannot run yet (its input data is not part of this version) is reported as
`skipped`, never as passed.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from itertools import pairwise
from typing import Any, Literal

import numpy as np
import numpy.typing as npt
from scipy import stats

Status = Literal["passed", "failed", "skipped"]

DRIFT_TOLERANCE = 0.10
FLOOD_VALIDATION_P = 0.01
LOW_AGREEMENT_R = 0.3
LOW_AGREEMENT_MAX_SHARE = 0.15


class QAError(RuntimeError):
    pass


@dataclass(frozen=True)
class GateResult:
    name: str
    status: Status
    blocking: bool
    detail: str = ""

    @property
    def stops_publish(self) -> bool:
        return self.blocking and self.status == "failed"


def _result(name: str, ok: bool, blocking: bool, detail: str = "") -> GateResult:
    return GateResult(name, "passed" if ok else "failed", blocking, "" if ok else detail)


def skipped(name: str, reason: str, *, blocking: bool = True) -> GateResult:
    return GateResult(name, "skipped", blocking, reason)


def coverage(cell_ids: set[str], scored: Mapping[tuple[str, str, int], set[str]]) -> GateResult:
    """Every cell has a score for every crop x bucket x window in this version."""
    gaps = {combo: len(cell_ids - ids) for combo, ids in scored.items() if cell_ids - ids}
    if not scored:
        return _result("coverage", False, True, "no scores in this version")
    return _result(
        "coverage", not gaps, True, f"cells without a score by crop/bucket/window: {gaps}"
    )


def score_range(scores: npt.ArrayLike) -> GateResult:
    """All scores are finite and within 0 to 100."""
    s = np.asarray(scores, dtype=np.float64)
    ok = bool(np.isfinite(s).all() and (s >= 0).all() and (s <= 100).all())
    return _result("range", ok, True, "scores outside 0..100 or not finite")


def quantile_tables(tables: Mapping[str, Sequence[float]]) -> GateResult:
    bad = [
        code
        for code, q in tables.items()
        if len(q) != 101
        or any(not math.isfinite(x) for x in q)
        or any(b < a for a, b in pairwise(q))
    ]
    return _result("quantile_tables", not bad, True, f"invalid tables: {bad}")


def drift(
    current: Mapping[str, Sequence[float]],
    previous: Mapping[str, Sequence[float]] | None,
    *,
    method_change: bool = False,
) -> GateResult:
    """Median of every indicator moves less than 10% against the previous version.

    The shift is relative to the previous median, or to the previous 10th to 90th
    percentile spread when that median is 0 (zero-inflated indicators).
    """
    if previous is None:
        return skipped("drift", "no previous data version")
    if method_change:
        return skipped("drift", "method_change declared in the run manifest")
    moved: dict[str, float] = {}
    for code, q in current.items():
        old = previous.get(code)
        if old is None:
            continue
        scale = abs(old[50]) or (old[90] - old[10])
        shift = abs(q[50] - old[50])
        rel = shift / scale if scale > 0 else (0.0 if shift == 0 else math.inf)
        if rel >= DRIFT_TOLERANCE:
            moved[code] = round(rel, 3)
    return _result("drift", not moved, True, f"median shifted 10% or more: {moved}")


def reference_locations(results: Sequence[Mapping[str, Any]], *, blocking: bool) -> GateResult:
    """Reference points land in their expected bands.

    Blocking only once the reference rows are verified (pipeline/qa/README.md): while
    they are draft a miss is a prompt to check the point, not to stop the release.
    """
    if not results:
        return skipped("reference_locations", "no reference expectations for this hazard")
    failed = [r["id"] for r in results if not r["ok"]]
    return _result(
        "reference_locations",
        not failed,
        blocking,
        f"{len(failed)} of {len(results)} outside: {failed}",
    )


def flood_validation(
    affected: npt.ArrayLike, unaffected: npt.ArrayLike, *, p_max: float = FLOOD_VALIDATION_P
) -> GateResult:
    """Flood scores are higher in the LGAs affected by the 2022 floods (Mann-Whitney, one-sided)."""
    a = np.asarray(affected, dtype=np.float64)
    u = np.asarray(unaffected, dtype=np.float64)
    if a.size < 5 or u.size < 5:
        return skipped("flood_validation_2022", "too few LGAs in one of the groups")
    test = stats.mannwhitneyu(a, u, alternative="greater")
    ok = bool(a.mean() > u.mean() and test.pvalue < p_max)
    return _result(
        "flood_validation_2022",
        ok,
        True,
        f"affected mean {a.mean():.1f} vs unaffected {u.mean():.1f}, p={test.pvalue:.3g}",
    )


def source_agreement(correlations: npt.ArrayLike) -> GateResult:
    """Warning: under 15% of cells have CHIRPS and ERA5-Land rainfall correlation below 0.3."""
    r = np.asarray(correlations, dtype=np.float64)
    r = r[np.isfinite(r)]
    if r.size == 0:
        return skipped("source_agreement", "no correlations computed", blocking=False)
    share = float((r < LOW_AGREEMENT_R).mean())
    return _result(
        "source_agreement",
        share < LOW_AGREEMENT_MAX_SHARE,
        False,
        f"{share:.1%} of cells below {LOW_AGREEMENT_R}",
    )


def golden_reports() -> GateResult:
    return skipped("golden_reports", "runs in CI: packages/scoring/tests/test_golden.py (M1-B4)")


def raise_for_blocking(results: Sequence[GateResult]) -> None:
    stopped = [f"{r.name}: {r.detail}" for r in results if r.stops_publish]
    if stopped:
        raise QAError("; ".join(stopped))


def report(results: Sequence[GateResult]) -> list[dict[str, Any]]:
    return [asdict(r) for r in results]
