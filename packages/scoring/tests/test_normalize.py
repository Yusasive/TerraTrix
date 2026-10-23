import pytest
from hypothesis import given
from hypothesis import strategies as st

from terratrix_scoring.normalize import percentile_from_quantiles, validate_quantiles

LINEAR = [float(k) for k in range(101)]  # q[k] = k, so percentile == value


@pytest.mark.parametrize(
    ("value", "expected"),
    [(-5.0, 0.0), (0.0, 0.0), (37.0, 37.0), (37.25, 37.25), (100.0, 100.0), (250.0, 100.0)],
)
def test_linear_quantiles(value: float, expected: float) -> None:
    assert percentile_from_quantiles(value, LINEAR) == pytest.approx(expected)


def test_inverted() -> None:
    assert percentile_from_quantiles(20.0, LINEAR, inverted=True) == pytest.approx(80.0)


def test_plateau_maps_to_middle() -> None:
    # 41% of farmland (q[0]..q[40]) has value 0, e.g. never inundated.
    q = [0.0] * 41 + [float(k) for k in range(1, 61)]
    assert percentile_from_quantiles(0.0, q) == pytest.approx(20.0)
    assert percentile_from_quantiles(0.5, q) == pytest.approx(40.5)


def test_validate_quantiles() -> None:
    validate_quantiles(LINEAR)
    with pytest.raises(ValueError, match="101"):
        validate_quantiles(LINEAR[:-1])
    with pytest.raises(ValueError, match="non-decreasing"):
        validate_quantiles([*LINEAR[:50], 10.0, *LINEAR[51:]])


def test_nan_rejected() -> None:
    with pytest.raises(ValueError, match="NaN"):
        percentile_from_quantiles(float("nan"), LINEAR)


sorted_quantiles = st.lists(
    st.floats(min_value=-1e6, max_value=1e6, allow_nan=False), min_size=101, max_size=101
).map(sorted)


@given(q=sorted_quantiles, a=st.floats(-2e6, 2e6), b=st.floats(-2e6, 2e6))
def test_monotonic_and_bounded(q: list[float], a: float, b: float) -> None:
    lo, hi = min(a, b), max(a, b)
    p_lo, p_hi = percentile_from_quantiles(lo, q), percentile_from_quantiles(hi, q)
    assert 0.0 <= p_lo <= p_hi <= 100.0
