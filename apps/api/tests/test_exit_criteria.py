"""M1 exit criteria that are checkable in code (MILESTONES §8.3)."""

from __future__ import annotations

import json
from typing import Any

import pytest
from httpx import AsyncClient

# Distinctive values: anything containing them in a log line is a leak.
LAT, LNG = 12.000123, 8.520456
REFERENCE = "LN-2027-LEAKTEST-0042"
BODY = {"latitude": LAT, "longitude": LNG, "crop_type": "maize", "client_reference": REFERENCE}


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _key(api: AsyncClient, owner: dict[str, str]) -> str:
    resp = await api.post(
        "/api/v1/api-keys", json={"label": "t"}, headers=_auth(owner["access_token"])
    )
    return str(resp.json()["key"])


async def test_re_requesting_a_report_returns_identical_bytes(
    api: AsyncClient, owner: dict[str, str], published: str
) -> None:
    key = await _key(api, owner)
    created = await api.post("/api/v1/risk-report", json=BODY, headers=_auth(key))
    assert created.status_code == 201
    report_id = created.json()["data"]["report_id"]

    first = await api.get(f"/api/v1/risk-report/{report_id}", headers=_auth(key))
    second = await api.get(f"/api/v1/risk-report/{report_id}", headers=_auth(key))
    assert first.status_code == second.status_code == 200
    assert first.content == second.content  # byte for byte, not just equal as JSON
    # ...and it is the stored report: three decimals, no processing time.
    stored: dict[str, Any] = json.loads(first.content)["data"]
    assert stored["location"]["latitude"] == 12.0
    assert "processing_ms" not in stored["metadata"]


async def test_no_coordinate_or_reference_reaches_any_log_line(
    api: AsyncClient,
    owner: dict[str, str],
    published: str,
    capfd: pytest.CaptureFixture[str],
) -> None:
    """Create, fetch, list and fail a report, then search everything the process printed."""
    key = await _key(api, owner)
    created = await api.post("/api/v1/risk-report", json=BODY, headers=_auth(key))
    report_id = created.json()["data"]["report_id"]
    await api.get(f"/api/v1/risk-report/{report_id}", headers=_auth(key))
    await api.get(f"/api/v1/risk-reports?client_reference={REFERENCE}", headers=_auth(key))
    # Error paths log too: a refused location and a refused body both carry the coordinates.
    await api.post(
        "/api/v1/risk-report",
        json={"latitude": 6.45, "longitude": 3.0, "crop_type": "maize"},  # sea
        headers=_auth(key),
    )
    await api.post("/api/v1/risk-report", json={**BODY, "crop_type": "banana"}, headers=_auth(key))

    out, err = capfd.readouterr()
    logged = out + err
    assert "report.created" in logged  # the logging really was on, so the search means something
    for secret in (str(LAT), str(LNG), "12.000123", "8.520456", REFERENCE, key):
        assert secret not in logged, f"{secret!r} appeared in the logs"
    # The coordinates are also not in the rounded form that is stored: only 3 decimals leave the DB.
    assert "12.000" not in logged
    assert "8.520" not in logged
