"""Point-level flood from the 30 m stack, confidence and the recommendation (M1-C4, M1-C7)."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

KANO = {"latitude": 12.000123, "longitude": 8.520456, "crop_type": "maize"}
LOW_AGREEMENT = {"latitude": 11.0, "longitude": 6.0, "crop_type": "maize"}  # outside the stack


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _test_key(api: AsyncClient, owner: dict[str, str]) -> str:
    resp = await api.post(
        "/api/v1/api-keys", json={"label": "t"}, headers=_auth(owner["access_token"])
    )
    return str(resp.json()["key"])


async def _report(api: AsyncClient, key: str, body: dict[str, Any]) -> dict[str, Any]:
    resp = await api.post("/api/v1/risk-report", json=body, headers=_auth(key))
    assert resp.status_code == 201, resp.text
    data: dict[str, Any] = resp.json()["data"]
    return data


def _expected_point_score() -> int:
    # HAND 3 m, river 1.2 km, water 20%, Rx5day 95 mm against the linear test tables:
    # HAND and DIST_RIVER are inverted. INUND_FREQ is missing, so weights are rescaled.
    pct = {"HAND": 97.0, "DIST_RIVER": 88.0, "GSW_OCC_500M": 20.0, "RX5DAY": 47.5}
    weight = {"HAND": 0.30, "DIST_RIVER": 0.15, "GSW_OCC_500M": 0.10, "RX5DAY": 0.10}
    return int(sum(weight[k] * pct[k] for k in pct) / sum(weight.values()) + 0.5)


async def test_flood_is_read_at_the_exact_point(
    api_stack: AsyncClient, owner_stack: dict[str, str], published: str
) -> None:
    key = await _test_key(api_stack, owner_stack)
    data = await _report(api_stack, key, KANO)
    flood = data["breakdown"]["flood_risk"]
    assert flood["basis"] == "point_30m"
    assert flood["resolution_m"] == 30
    assert flood["evidence"]["elevation_m"] == 480
    assert flood["evidence"]["height_above_nearest_drainage_m"] == 3.0
    assert flood["evidence"]["distance_to_major_river_km"] == 1.2
    assert flood["evidence"]["surface_water_occurrence_pct"] == 20
    assert flood["score"] == _expected_point_score() == 75
    assert flood["level"] == "EXTREME"
    assert flood["reasons"][0]["code"] == "FLD_LOW_HAND"
    assert "3.0 m" in flood["reasons"][0]["text"]
    codes = [n["code"] for n in data["notices"]]
    assert "FLOOD_CELL_AVERAGE" not in codes  # this is the plot, not the area
    assert "DATA_INDICATOR_UNAVAILABLE" in codes  # no Sentinel-1 history yet


async def test_confidence_and_recommendation_at_30_m(
    api_stack: AsyncClient, owner_stack: dict[str, str], published: str
) -> None:
    key = await _test_key(api_stack, owner_stack)
    data = await _report(api_stack, key, KANO)
    # 0.30 x 1.0 (30 m) + 0.30 x 0.8 (agreement) + 0.20 x 1.0 (complete) + 0.20 x 0
    # (no Sentinel-1) - 0.15 x 1 (INUND_FREQ missing) = 0.59
    assert data["risk_summary"]["confidence"] == {"score": 0.59, "level": "MEDIUM"}
    score = data["risk_summary"]["composite_score"]
    rec = data["recommendation"]
    assert rec["policy_version"] == "terratrix_default_v1"
    assert rec["disclaimer"].startswith("Decision support only")
    expected = (
        "MANUAL_REVIEW"
        if score >= 75
        else "REQUIRE_INSURANCE_OR_REDUCED_LTV"
        if score >= 50
        else "STANDARD_TERMS_MONITOR"
        if score >= 25
        else "STANDARD_TERMS"
    )
    assert rec["code"] == expected
    assert all(n["code"] != "CONFIDENCE_PENDING" for n in data["notices"])


async def test_without_a_stack_flood_falls_back_to_the_cell_average(
    api: AsyncClient, owner: dict[str, str], published: str
) -> None:
    key = await _test_key(api, owner)
    data = await _report(api, key, KANO)
    assert data["breakdown"]["flood_risk"]["basis"] == "cell_average"
    # Resolution 0.7: 0.21 + 0.24 + 0.20 - 0.15 = 0.50, the Medium threshold.
    assert data["risk_summary"]["confidence"] == {"score": 0.5, "level": "MEDIUM"}
    assert "FLOOD_CELL_AVERAGE" in [n["code"] for n in data["notices"]]


async def test_point_outside_the_stack_falls_back_and_poor_agreement_is_low(
    api_stack: AsyncClient, owner_stack: dict[str, str], published: str
) -> None:
    key = await _test_key(api_stack, owner_stack)
    data = await _report(api_stack, key, LOW_AGREEMENT)
    assert data["breakdown"]["flood_risk"]["basis"] == "cell_average"
    # 0.21 + 0.30 x 0 + 0.20 - 0.15 = 0.26
    assert data["risk_summary"]["confidence"] == {"score": 0.26, "level": "LOW"}
    assert data["recommendation"]["code"] == "MANUAL_REVIEW"  # the low-confidence rule goes first
    codes = [n["code"] for n in data["notices"]]
    assert "DATA_LOW_CONFIDENCE" in codes


async def test_unreadable_stack_does_not_fail_the_report(
    db_settings: Any, clean_db: None, published: str, outbox: Any
) -> None:
    from asgi_lifespan import LifespanManager
    from httpx import ASGITransport

    from app.main import create_app

    from .conftest import _signed_in_owner

    settings = db_settings.model_copy(update={"flood_stack_path": "/nonexistent/stack.tif"})
    app = create_app(settings, email_sender=outbox)
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as api,
    ):
        owner = await _signed_in_owner(api, outbox)
        key = await _test_key(api, owner)
        data = await _report(api, key, KANO)
    assert data["breakdown"]["flood_risk"]["basis"] == "cell_average"
    assert data["risk_summary"]["confidence"]["score"] == 0.5


async def test_stored_confidence_and_policy_version(
    api_stack: AsyncClient, owner_stack: dict[str, str], published: str, app_db_url: str
) -> None:
    key = await _test_key(api_stack, owner_stack)
    created = await _report(api_stack, key, KANO)
    items = (await api_stack.get("/api/v1/risk-reports", headers=_auth(key))).json()["data"]
    assert items[0]["composite_score"] == created["risk_summary"]["composite_score"]

    engine = create_async_engine(app_db_url.replace("tt_app:tt_app", "terratrix:terratrix"))
    try:
        async with engine.connect() as conn:
            row = (
                await conn.execute(
                    text(
                        "SELECT composite_score, risk_level, confidence, policy_version "
                        "FROM reports.risk_reports WHERE id = :r"
                    ),
                    {"r": created["report_id"]},
                )
            ).one()
    finally:
        await engine.dispose()
    assert row.composite_score == created["risk_summary"]["composite_score"]
    assert row.risk_level == created["risk_summary"]["risk_level"]
    assert abs(row.confidence - 0.59) < 1e-6
    assert row.policy_version == "terratrix_default_v1"
