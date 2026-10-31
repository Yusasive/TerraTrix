"""Point flood scoring from the flood stack (ARCHITECTURE §8.6, ADR-005).

The pipeline writes the stack as uint16 for every band; `decode_pixel` reverses that.
Indicators that are missing at the point (no Sentinel-1 yet, no drainage reached for
HAND) are left out, and `subscore` redistributes their weight.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from terratrix_scoring.config import ModelConfig
from terratrix_scoring.normalize import percentile_from_quantiles
from terratrix_scoring.subscore import HazardResult, IndicatorInput, subscore
from terratrix_scoring.types import Hazard

NODATA = 65535
ELEV_OFFSET = 32768
BAND_NAMES = ("ELEV", "HAND", "DIST_RIVER", "GSW_OCC_500M", "INUND_FREQ", "S1_COVERAGE")
HAND_PER_UNIT_M = 0.1  # decimetres
DIST_PER_UNIT_M = 10.0  # tens of metres


@dataclass(frozen=True)
class FloodPoint:
    """Flood indicator values at one location; None where the stack has no data."""

    elev_m: float | None = None
    hand_m: float | None = None
    dist_river_m: float | None = None
    gsw_occ_500m: float | None = None  # 0 to 100
    inund_freq: float | None = None  # 0 to 1, from Sentinel-1
    rx5day_mm: float | None = None  # from the rainfall pipeline, per climate pixel
    s1_seasons: int = 0


def decode_pixel(raw: Sequence[int], rx5day_mm: float | None = None) -> FloodPoint:
    """Decode the six uint16 band values of one stack pixel."""
    if len(raw) != len(BAND_NAMES):
        raise ValueError(f"expected {len(BAND_NAMES)} bands, got {len(raw)}")
    elev, hand, dist, gsw, freq, s1 = (int(x) for x in raw)

    def valid(x: int) -> bool:
        return x != NODATA

    return FloodPoint(
        elev_m=float(elev - ELEV_OFFSET) if valid(elev) else None,
        hand_m=hand * HAND_PER_UNIT_M if valid(hand) else None,
        dist_river_m=dist * DIST_PER_UNIT_M if valid(dist) else None,
        gsw_occ_500m=float(gsw) if valid(gsw) else None,
        inund_freq=freq / 100 if valid(freq) else None,
        rx5day_mm=rx5day_mm,
        s1_seasons=0 if not valid(s1) else s1,
    )


def indicator_values(point: FloodPoint) -> dict[str, float | None]:
    """Raw values by indicator code. INUND_FREQ is stored as a share, scored as a share."""
    return {
        "INUND_FREQ": point.inund_freq,
        "HAND": point.hand_m,
        "DIST_RIVER": point.dist_river_m,
        "GSW_OCC_500M": point.gsw_occ_500m,
        "RX5DAY": point.rx5day_mm,
    }


def score_flood(
    point: FloodPoint, quantiles: Mapping[str, Sequence[float]], cfg: ModelConfig
) -> HazardResult:
    """Flood sub-score at a point. `quantiles` maps indicator code to its 101-point table.

    A value that is missing, or an indicator with no quantile table, counts as
    unavailable. At least one indicator must remain (otherwise `subscore` raises).
    """
    inputs: dict[str, IndicatorInput | None] = {}
    for code, value in indicator_values(point).items():
        table = quantiles.get(code)
        if value is None or table is None or math.isnan(value):
            inputs[code] = None
            continue
        pct = percentile_from_quantiles(value, table, inverted=code in cfg.inverted)
        inputs[code] = IndicatorInput(percentile=pct)
    return subscore(Hazard.FLOOD, inputs, cfg)
