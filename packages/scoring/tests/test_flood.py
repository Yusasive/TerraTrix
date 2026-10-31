import pytest

from terratrix_scoring import FloodPoint, ModelConfig, decode_pixel, score_flood
from terratrix_scoring.flood import ELEV_OFFSET, NODATA
from terratrix_scoring.normalize import quantiles_of

# Population 0..100 for every indicator: the value is its own percentile.
LINEAR = [float(i) for i in range(101)]
TABLES = {k: LINEAR for k in ("INUND_FREQ", "HAND", "DIST_RIVER", "GSW_OCC_500M", "RX5DAY")}


def test_decode_pixel_scales_and_nodata() -> None:
    p = decode_pixel([ELEV_OFFSET + 69, 177, 154, 40, NODATA, 0], rx5day_mm=90.0)
    assert p == FloodPoint(
        elev_m=69.0, hand_m=17.7, dist_river_m=1540.0, gsw_occ_500m=40.0,
        inund_freq=None, rx5day_mm=90.0, s1_seasons=0,
    )  # fmt: skip
    assert decode_pixel([NODATA] * 6).hand_m is None
    with pytest.raises(ValueError, match="6 bands"):
        decode_pixel([1, 2, 3])


def test_all_indicators_weighted(cfg: ModelConfig) -> None:
    # HAND and DIST_RIVER are inverted: a value of 90 ranks 10.
    point = FloodPoint(hand_m=90, dist_river_m=90, gsw_occ_500m=50, inund_freq=20, rx5day_mm=70)
    r = score_flood(point, TABLES, cfg)
    expected = 0.35 * 20 + 0.30 * 10 + 0.15 * 10 + 0.10 * 50 + 0.10 * 70
    assert r.score == round(expected)
    assert not r.missing


def test_missing_inund_freq_redistributes_weight(cfg: ModelConfig) -> None:
    point = FloodPoint(hand_m=10, dist_river_m=10, gsw_occ_500m=0, rx5day_mm=50)
    r = score_flood(point, TABLES, cfg)
    assert r.missing == {"INUND_FREQ"}
    assert sum(r.weights.values()) == pytest.approx(1.0)
    assert r.weights["HAND"] == pytest.approx(0.30 / 0.65)
    expected = (0.30 * 90 + 0.15 * 90 + 0.10 * 0 + 0.10 * 50) / 0.65
    assert r.score == round(expected)


def test_missing_table_counts_as_missing(cfg: ModelConfig) -> None:
    point = FloodPoint(hand_m=10, rx5day_mm=50)
    tables = {k: v for k, v in TABLES.items() if k != "RX5DAY"}
    assert score_flood(point, tables, cfg).missing >= {"RX5DAY"}


def test_nothing_available_raises(cfg: ModelConfig) -> None:
    with pytest.raises(ValueError, match="no flood indicators"):
        score_flood(FloodPoint(), TABLES, cfg)


def test_zero_hand_ranks_highest_risk_against_real_distribution(cfg: ModelConfig) -> None:
    hand = quantiles_of([0.0] * 5 + [float(x) for x in range(1, 96)])
    r = score_flood(FloodPoint(hand_m=0.0), {"HAND": hand}, cfg)
    assert r.percentiles["HAND"] == 100.0  # on the channel: inverted min plateau
