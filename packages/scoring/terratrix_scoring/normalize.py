"""Normalization: raw indicator value -> national percentile rank (TRD §18.2, ARCHITECTURE C4).

The pipeline stores, per indicator, a 101-point quantile array q where q[k] is the
k-th percentile of that indicator across Nigerian cropland. Converting a value back
to a percentile is the inverse lookup, done with linear interpolation.
"""

from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from collections.abc import Sequence
from itertools import pairwise

QUANTILE_POINTS = 101


def validate_quantiles(quantiles: Sequence[float]) -> None:
    if len(quantiles) != QUANTILE_POINTS:
        raise ValueError(f"expected {QUANTILE_POINTS} quantiles, got {len(quantiles)}")
    if any(math.isnan(q) for q in quantiles):
        raise ValueError("quantiles contain NaN")
    if any(b < a for a, b in pairwise(quantiles)):
        raise ValueError("quantiles must be non-decreasing")


def percentile_from_quantiles(
    value: float, quantiles: Sequence[float], *, inverted: bool = False
) -> float:
    """Return the percentile rank (0 to 100) of `value` against `quantiles`.

    Higher output always means higher risk: set `inverted=True` for indicators
    where a larger raw value is safer (e.g. HAND, distance to river).

    Plateaus (several quantiles equal) map to the middle of the plateau, except at
    the ends of the distribution: a plateau at the minimum ranks 0 and one at the
    maximum ranks 100. Zero-inflated hazards (never flooded, no heat days) are the
    least exposed farmland and must rank lowest, not at the middle of the zeros
    (decision R14/R18, 24 Oct 2026).
    """
    if math.isnan(value):
        raise ValueError("value is NaN")
    lo = bisect_left(quantiles, value)
    hi = bisect_right(quantiles, value)

    if lo == len(quantiles):  # above every quantile
        pct = 100.0
    elif hi == 0 or lo == 0:  # below every quantile, or equal to the minimum: least exposed
        pct = 0.0
    elif hi == len(quantiles):  # equals the maximum: most exposed
        pct = 100.0
    elif lo != hi:  # equals one or more interior quantiles: middle of the plateau
        pct = (lo + hi - 1) / 2
    else:  # strictly between q[lo-1] and q[lo]
        q0, q1 = quantiles[lo - 1], quantiles[lo]
        pct = (lo - 1) + (value - q0) / (q1 - q0)

    return 100.0 - pct if inverted else pct
