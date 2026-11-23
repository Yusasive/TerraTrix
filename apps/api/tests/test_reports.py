"""POST/GET risk reports against a tiny published data version (M1-C4 to C9)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from cryptography.exceptions import InvalidTag
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.modules.privacy.crypto import CoordinateCipher, LocalKeyProvider, SealedCoordinates

MigratorSql = Callable[..., Awaitable[None]]
KANO = {"latitude": 12.000123, "longitude": 8.520456, "crop_type": "maize"}


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _test_key(
    api: AsyncClient, owner: dict[str, str], scopes: list[str] | None = None
) -> str:
    body: dict[str, Any] = {"label": "tests"}
    if scopes:
        body["scopes"] = scopes
    resp = await api.post("/api/v1/api-keys", json=body, headers=_auth(owner["access_token"]))
    assert resp.status_code == 201
    return str(resp.json()["key"])


async def _report(
    api: AsyncClient, token: str, body: dict[str, Any] | None = None, **headers: str
) -> Any:
    return await api.post(
        "/api/v1/risk-report", json=body or KANO, headers={**_auth(token), **headers}
    )


async def test_create_report_with_drought_only(
    api: AsyncClient, owner: dict[str, str], published: str
) -> None:
    key = await _test_key(api, owner)
    resp = await _report(api, key, {**KANO, "client_reference": "LN-2027-000418"})
    assert resp.status_code == 201, resp.text
    data = resp.json()["data"]
    assert data["report_id"].startswith("rpt_")
    assert data["livemode"] is False
    # Full precision goes back to the caller.
    assert data["location"]["latitude"] == 12.000123
    assert data["location"]["state"] == "Kano"
    assert data["location"]["agro_ecological_zone"] == "SUDAN_SAVANNA"
    assert data["crop"]["planting_bucket"] == "MAIN"
    assert data["crop"]["sensitive_stage"]["name"] == "flowering"

    drought = data["breakdown"]["drought_risk"]
    assert drought["level"] in {"HIGH", "EXTREME"}
    assert drought["evidence"]["seasonal_rainfall_mean_mm"] == 520
    assert drought["evidence"]["rainfall_trend_mm_per_decade"] == -21.0
    assert drought["evidence"]["rainfall_trend_significant"] is True
    assert drought["reasons"][0]["code"] == "DRT_FREQUENT_DROUGHT"
    assert "40% of the last 30 seasons" in drought["reasons"][0]["text"]

    # Flood comes from the cell average; heat from the ERA5-Land pixel.
    flood = data["breakdown"]["flood_risk"]
    assert flood["basis"] == "cell_average"
    assert flood["level"] in {"MODERATE", "HIGH", "EXTREME"}
    assert flood["evidence"]["height_above_nearest_drainage_m"] == 2.5
    assert flood["evidence"]["distance_to_major_river_km"] == 0.8
    assert flood["evidence"]["satellite_flood_history_included"] is False
    assert flood["reasons"][0]["code"] == "FLD_LOW_HAND"
    assert "2.5 m" in flood["reasons"][0]["text"]
    assert "COPERNICUS_DEM_GLO30" in data["metadata"]["data_sources"]
    heat = data["breakdown"]["heat_stress"]
    assert heat["level"] in {"HIGH", "EXTREME"}
    assert heat["evidence"]["sensitive_stage"] == "flowering"
    assert heat["evidence"]["heat_limit_c"] == 35
    assert heat["evidence"]["heat_days_per_season_mean"] == 7.5
    assert heat["evidence"]["heat_days_trend_per_decade"] == 2.5
    assert heat["evidence"]["heat_days_trend_significant"] is True
    assert heat["evidence"]["from_neighbouring_pixel"] is False
    assert heat["reasons"][0]["code"] == "HT_SENSITIVE_STAGE_HEAT"
    assert "35°C during flowering" in heat["reasons"][0]["text"]

    # All three hazards: composite and dominant hazard. Agreement is published for this
    # cell, so confidence and the recommendation follow (no stack here: cell-average flood).
    summary = data["risk_summary"]
    scores = {
        h: data["breakdown"][f"{h}_risk" if h != "heat" else "heat_stress"]["score"]
        for h in ("flood", "drought", "heat")
    }
    weighted = 0.35 * scores["flood"] + 0.40 * scores["drought"] + 0.25 * scores["heat"]
    expected = round(max(weighted, 0.85 * max(scores.values())) + 1e-9)
    assert summary["composite_score"] == expected
    assert summary["risk_level"] in {"MODERATE", "HIGH", "EXTREME"}
    assert summary["dominant_hazard"] == max(scores, key=lambda h: scores[h])
    assert summary["confidence"] == {"score": 0.5, "level": "MEDIUM"}
    assert data["recommendation"]["policy_version"] == "terratrix_default_v1"
    assert all(n["code"] != "CONFIDENCE_PENDING" for n in data["notices"])
    assert data["metadata"]["data_version"] == published

    # Stored copy keeps 3 decimals only.
    stored = (await api.get(f"/api/v1/risk-report/{data['report_id']}", headers=_auth(key))).json()[
        "data"
    ]
    assert stored["location"]["latitude"] == 12.0
    assert stored["location"]["longitude"] == 8.52


async def test_coordinates_encrypted_and_usage_recorded(
    api: AsyncClient, owner: dict[str, str], published: str, app_db_url: str
) -> None:
    key = await _test_key(api, owner)
    report_id = (await _report(api, key)).json()["data"]["report_id"]
    migrator = app_db_url.replace("tt_app:tt_app", "terratrix:terratrix")
    engine = create_async_engine(migrator)
    try:
        async with engine.connect() as conn:
            req = (
                await conn.execute(
                    text(
                        "SELECT coords_enc, dek_enc, key_ref, purge_after - now() AS keep FROM "
                        "reports.report_requests WHERE report_id = :r"
                    ),
                    {"r": report_id},
                )
            ).one()
            usage = (
                await conn.execute(
                    text(
                        "SELECT event_type, unit_price_kobo FROM billing.usage_events WHERE report_id = :r"
                    ),
                    {"r": report_id},
                )
            ).one()
            payload = (
                await conn.execute(
                    text("SELECT payload::text FROM reports.risk_reports WHERE id = :r"),
                    {"r": report_id},
                )
            ).scalar_one()
    finally:
        await engine.dispose()
    assert b"12.000123" not in bytes(req.coords_enc)
    assert "12.000123" not in payload
    assert 89 <= req.keep.days <= 90  # default retention: 90 days
    cipher = CoordinateCipher(LocalKeyProvider(bytes(32)))
    sealed = SealedCoordinates(bytes(req.coords_enc), bytes(req.dek_enc), req.key_ref)
    assert cipher.open(owner["org_id"], report_id, sealed) == (12.000123, 8.520456)
    with pytest.raises(InvalidTag):
        cipher.open(owner["org_id"], "rpt_other", sealed)  # bound to its report
    assert (usage.event_type, usage.unit_price_kobo) == ("report_sandbox", 0)


@pytest.mark.parametrize(
    ("body", "status", "code"),
    [
        ({**KANO, "latitude": 3.5, "longitude": 3.0}, 422, "location_out_of_coverage"),  # Atlantic
        (
            {**KANO, "latitude": 13.95, "longitude": 8.0},
            422,
            "location_out_of_coverage",
        ),  # border cell, outside
        ({**KANO, "crop_type": "coffee"}, 422, "unsupported_crop"),
        ({**KANO, "crop_type": "rice"}, 422, "season_not_available"),
        ({**KANO, "historical_years": 20}, 422, "validation_error"),
        ({**KANO, "season_start": "2027-01-10"}, 422, "validation_error"),  # no maize bucket near
        ({**KANO, "latitude": 12.0000001}, 422, "validation_error"),  # 7 decimals
    ],
)
async def test_rejections(
    api: AsyncClient,
    owner: dict[str, str],
    published: str,
    body: dict[str, Any],
    status: int,
    code: str,
) -> None:
    key = await _test_key(api, owner)
    resp = await _report(api, key, body)
    assert resp.status_code == status, resp.text
    assert resp.json()["error_code"] == code


@pytest.mark.parametrize(
    "reference", ["08031234567", "+234 803 123 4567", "ada@example.com", "BVN 22212345678"]
)
async def test_pii_in_client_reference_rejected_without_echo(
    api: AsyncClient, owner: dict[str, str], published: str, reference: str
) -> None:
    key = await _test_key(api, owner)
    resp = await _report(api, key, {**KANO, "client_reference": reference})
    assert resp.status_code == 422
    assert resp.json()["error_code"] == "pii_detected"
    assert reference not in resp.text


async def test_lga_split_cell_uses_exact_boundary(
    api: AsyncClient, owner: dict[str, str], published: str
) -> None:
    key = await _test_key(api, owner)
    resp = await _report(api, key, {"latitude": 9.0, "longitude": 7.5, "crop_type": "maize"})
    assert resp.status_code == 201, resp.text
    assert (
        resp.json()["data"]["location"]["lga"] == "Split East"
    )  # not the cell's default "Split West"


async def test_idempotency(api: AsyncClient, owner: dict[str, str], published: str) -> None:
    key = await _test_key(api, owner)
    first = await _report(api, key, KANO, **{"Idempotency-Key": "abc-123"})
    again = await _report(api, key, KANO, **{"Idempotency-Key": "abc-123"})
    assert again.status_code == 201
    assert again.headers["Idempotent-Replayed"] == "true"
    assert again.json()["data"]["report_id"] == first.json()["data"]["report_id"]
    other = await _report(
        api, key, {**KANO, "client_reference": "LN-2"}, **{"Idempotency-Key": "abc-123"}
    )
    assert other.status_code == 409
    assert other.json()["error_code"] == "idempotency_conflict"
    listed = (await api.get("/api/v1/risk-reports", headers=_auth(key))).json()["data"]
    assert len(listed) == 1


async def test_scope_required(api: AsyncClient, owner: dict[str, str], published: str) -> None:
    read_only = await _test_key(api, owner, scopes=["reports:read"])
    resp = await _report(api, read_only)
    assert resp.status_code == 403
    assert resp.json()["error_code"] == "insufficient_scope"


async def test_live_reports_count_against_quota_and_repeat_cells(
    api: AsyncClient,
    owner: dict[str, str],
    published: str,
    migrator_sql: MigratorSql,
    app_db_url: str,
) -> None:
    await migrator_sql(
        "UPDATE tenant.organizations SET monthly_quota = 2 WHERE id = :o", o=owner["org_id"]
    )
    token = owner["access_token"]  # a signed-in user creates live reports
    first = await _report(api, token)
    second = await _report(api, token)
    third = await _report(api, token)
    assert first.status_code == second.status_code == 201
    assert first.json()["data"]["livemode"] is True
    assert third.status_code == 429
    assert third.json()["error_code"] == "quota_exceeded"

    engine = create_async_engine(app_db_url.replace("tt_app:tt_app", "terratrix:terratrix"))
    try:
        async with engine.connect() as conn:
            events = [
                r[0]
                for r in await conn.execute(
                    text(
                        "SELECT event_type FROM billing.usage_events WHERE org_id = :o ORDER BY id"
                    ),
                    {"o": owner["org_id"]},
                )
            ]
    finally:
        await engine.dispose()
    assert events == ["report_standard", "report_repeat_cell"]


async def test_list_pagination_and_mode_separation(
    api: AsyncClient, owner: dict[str, str], published: str
) -> None:
    key = await _test_key(api, owner)
    ids = [
        (await _report(api, key, {**KANO, "client_reference": f"LN-{i}"})).json()["data"][
            "report_id"
        ]
        for i in range(3)
    ]
    await _report(api, owner["access_token"])  # one live report

    page = (await api.get("/api/v1/risk-reports?limit=2", headers=_auth(key))).json()
    assert [r["report_id"] for r in page["data"]] == ids[::-1][:2]
    rest = (
        await api.get(
            f"/api/v1/risk-reports?limit=2&cursor={page['next_cursor']}", headers=_auth(key)
        )
    ).json()
    assert [r["report_id"] for r in rest["data"]] == [ids[0]]
    assert rest["next_cursor"] is None

    by_ref = (
        await api.get("/api/v1/risk-reports?client_reference=LN-1", headers=_auth(key))
    ).json()["data"]
    assert [r["report_id"] for r in by_ref] == [ids[1]]

    # The test key never sees the live report; the user (live) sees only it.
    live = (await api.get("/api/v1/risk-reports", headers=_auth(owner["access_token"]))).json()[
        "data"
    ]
    assert len(live) == 1
    assert (
        await api.get(f"/api/v1/risk-report/{ids[0]}", headers=_auth(owner["access_token"]))
    ).status_code == 200


async def test_other_organization_cannot_read_report(
    api: AsyncClient, owner: dict[str, str], published: str, migrator_sql: MigratorSql
) -> None:
    key = await _test_key(api, owner)
    report_id = (await _report(api, key)).json()["data"]["report_id"]
    await migrator_sql(
        "INSERT INTO tenant.organizations (id, name, type) VALUES ('org_other', 'Other MFB', 'mfb')"
    )
    await migrator_sql(
        "INSERT INTO tenant.memberships (org_id, user_id, role) VALUES ('org_other', :u, 'owner')",
        u=owner["user_id"],
    )
    session = (
        await api.post(
            "/api/v1/auth/login",
            json={
                "email": "owner@first.example",
                "password": "a long enough passphrase",
                "organization_id": "org_other",
            },
        )
    ).json()
    resp = await api.get(f"/api/v1/risk-report/{report_id}", headers=_auth(session["access_token"]))
    assert resp.status_code == 404


async def test_flood_unavailable_when_the_version_has_none(
    api: AsyncClient, owner: dict[str, str], published: str
) -> None:
    key = await _test_key(api, owner)
    split = {"latitude": 9.0, "longitude": 7.5, "crop_type": "maize"}  # seeded without flood
    resp = await _report(api, key, split)
    assert resp.status_code == 201, resp.text
    data = resp.json()["data"]
    assert data["breakdown"]["flood_risk"]["available"] is False
    assert data["notices"][0]["text"].startswith("Flood and heat scores")
    assert all(n["code"] != "FLOOD_CELL_AVERAGE" for n in data["notices"])


async def test_no_composite_until_all_three_hazards_are_present(
    api: AsyncClient, owner: dict[str, str], published: str
) -> None:
    key = await _test_key(api, owner)
    flood_only = {"latitude": 10.0, "longitude": 8.0, "crop_type": "maize"}
    data = (await _report(api, key, flood_only)).json()["data"]
    assert data["breakdown"]["flood_risk"]["score"] is not None
    assert data["breakdown"]["heat_stress"]["available"] is False
    assert data["risk_summary"]["composite_score"] is None
    assert data["risk_summary"]["dominant_hazard"] is None
    assert data["notices"][0]["code"] == "DATA_HAZARDS_PENDING"
    assert data["notices"][0]["text"].startswith("Heat score is not yet available")
    none = (
        await _report(api, key, {"latitude": 9.0, "longitude": 7.5, "crop_type": "maize"})
    ).json()
    assert none["data"]["notices"][0]["text"].startswith("Flood and heat scores are")


async def test_list_shows_the_stored_composite_and_level(
    api: AsyncClient, owner: dict[str, str], published: str
) -> None:
    key = await _test_key(api, owner)
    created = (await _report(api, key)).json()["data"]["risk_summary"]
    items = (await api.get("/api/v1/risk-reports", headers=_auth(key))).json()["data"]
    assert items[0]["composite_score"] == created["composite_score"]
    assert items[0]["risk_level"] == created["risk_level"]
    assert items[0]["composite_score"] is not None


async def test_list_items_carry_every_hazard_score_and_confidence(
    api: AsyncClient, owner: dict[str, str], published: str
) -> None:
    key = await _test_key(api, owner)
    # Kano has drought only in this fixture's data version; the other hazards are not available.
    full = (await _report(api, key)).json()["data"]
    none = (
        await _report(api, key, {"latitude": 9.0, "longitude": 7.5, "crop_type": "maize"})
    ).json()["data"]
    items = {
        i["report_id"]: i
        for i in (await api.get("/api/v1/risk-reports", headers=_auth(key))).json()["data"]
    }
    for created in (full, none):
        item = items[created["report_id"]]
        blocks = created["breakdown"]
        assert item["drought_score"] == blocks["drought_risk"]["score"]
        assert item["flood_score"] == blocks["flood_risk"]["score"]
        assert item["heat_score"] == blocks["heat_stress"]["score"]
        assert item["dominant_hazard"] == created["risk_summary"]["dominant_hazard"]
        confidence = created["risk_summary"]["confidence"]
        assert item["confidence_level"] == (confidence["level"] if confidence else None)
