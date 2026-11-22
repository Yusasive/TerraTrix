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


async def _second_owner(api: AsyncClient, outbox: Any) -> dict[str, str]:
    """A verified owner of a different organization."""
    import re
    from urllib.parse import unquote

    body = {
        "email": "owner@second.example",
        "password": "a long enough passphrase",
        "name": "Owner Two",
        "organization_name": "Second MFB",
        "organization_type": "mfb",
    }
    assert (await api.post("/api/v1/auth/signup", json=body)).status_code == 202
    token = unquote(re.search(r"\?token=(\S+)", outbox.sent[-1].body).group(1))  # type: ignore[union-attr]
    assert (await api.post("/api/v1/auth/verify-email", json={"token": token})).status_code == 204
    session = (
        await api.post(
            "/api/v1/auth/login", json={"email": body["email"], "password": body["password"]}
        )
    ).json()
    return {
        "access_token": session["access_token"],
        "org_id": session["organization"]["organization_id"],
    }


async def test_every_tenant_route_is_isolated_between_organizations(
    api: AsyncClient, owner: dict[str, str], published: str, outbox: Any
) -> None:
    """Organization A owns a report and a key; organization B can reach none of it, on any route."""
    key_a = await _key(api, owner)
    report_id = (await api.post("/api/v1/risk-report", json=BODY, headers=_auth(key_a))).json()[
        "data"
    ]["report_id"]
    keys_a = (await api.get("/api/v1/api-keys", headers=_auth(owner["access_token"]))).json()[
        "data"
    ]
    key_id = keys_a[0]["id"]

    other = await _second_owner(api, outbox)
    b = _auth(other["access_token"])

    # GET /risk-report/{id}: not found, not forbidden: B cannot even learn it exists.
    assert (await api.get(f"/api/v1/risk-report/{report_id}", headers=b)).status_code == 404
    # GET /risk-reports: B's list is empty and carries none of A's data.
    listed = await api.get("/api/v1/risk-reports", headers=b)
    assert listed.status_code == 200
    assert listed.json()["data"] == []
    assert report_id not in listed.text
    # Filtering by A's client reference finds nothing either.
    by_ref = await api.get(f"/api/v1/risk-reports?client_reference={REFERENCE}", headers=b)
    assert by_ref.json()["data"] == []
    # GET /api-keys: B sees none of A's keys; DELETE /api-keys/{id}: A's key survives.
    assert (await api.get("/api/v1/api-keys", headers=b)).json()["data"] == []
    assert (await api.delete(f"/api/v1/api-keys/{key_id}", headers=b)).status_code in {403, 404}
    still = await api.get("/api/v1/api-keys", headers=_auth(owner["access_token"]))
    assert [k["id"] for k in still.json()["data"]] == [key_id]
    assert still.json()["data"][0]["revoked_at"] is None
    # A's API key keeps working for A, and B's token is not A's: /me names B's organization.
    assert (
        await api.get(f"/api/v1/risk-report/{report_id}", headers=_auth(key_a))
    ).status_code == 200
    me = (await api.get("/api/v1/me", headers=b)).json()
    assert me["organization"]["organization_id"] == other["org_id"] != owner["org_id"]
    # And B's own reports are B's: A cannot see them.
    key_b = (await api.post("/api/v1/api-keys", json={"label": "b"}, headers=b)).json()["key"]
    b_report = (await api.post("/api/v1/risk-report", json=BODY, headers=_auth(key_b))).json()[
        "data"
    ]
    assert (
        await api.get(f"/api/v1/risk-report/{b_report['report_id']}", headers=_auth(key_a))
    ).status_code == 404
