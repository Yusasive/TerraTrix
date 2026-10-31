"""Sentry scrubbing (M1-C8): nothing personal or secret may leave in an event."""

from __future__ import annotations

import json
from typing import Any

from pydantic import SecretStr

from app.core.config import Environment, Settings
from app.core.logging import REDACTED
from app.core.sentry import init_sentry, scrub_breadcrumb, scrub_event, scrub_string

LAT, LNG = "12.000123", "8.520456"
KEY = "tt_live_8f3kAbCdEfGhIjKl"
JWT = "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiJ1c3JfMSJ9.c2lnbmF0dXJl"


def _event() -> dict[str, Any]:
    return {
        "message": f"failed for latitude={LAT}&longitude={LNG} ref LN-2027-1",
        "request": {
            "url": f"https://api.terratrix.io/api/v1/risk-report?latitude={LAT}&longitude={LNG}",
            "query_string": f"latitude={LAT}",
            "method": "POST",
            "data": {"latitude": 12.000123, "longitude": 8.520456, "crop_type": "maize"},
            "cookies": {"session": "abc"},
            "headers": {
                "Authorization": f"Bearer {KEY}",
                "X-API-Key": KEY,
                "Content-Type": "application/json",
                "X-Forwarded-For": "102.89.1.1",
            },
        },
        "user": {"id": "usr_1", "email": "officer@bank.example", "ip_address": "102.89.1.1"},
        "exception": {
            "values": [
                {
                    "type": "ValueError",
                    "value": f"bad point {LAT}, {LNG} for farmer 08031234567 (a@b.example)",
                    "stacktrace": {
                        "frames": [
                            {
                                "function": "locate",
                                "vars": {"lat": 12.000123, "lng": 8.520456},
                                "context_line": f'token = "{JWT}"',
                            }
                        ]
                    },
                }
            ]
        },
        "extra": {
            "client_reference": "LN-2027-000418",
            "bvn": "22212345678",
            "note": f"sent {LAT},{LNG}",
            "nested": [{"password": "hunter2"}],
            "cell_id": "87a5a8d4effffff",
        },
        "tags": {"route": "/api/v1/risk-report"},
    }


def test_event_contains_no_personal_or_secret_values() -> None:
    cleaned = json.dumps(scrub_event(_event()))
    for leaked in (
        LAT,
        LNG,
        KEY,
        JWT,
        "officer@bank.example",
        "a@b.example",
        "08031234567",
        "22212345678",
        "LN-2027-000418",
        "hunter2",
        "102.89.1.1",
        "abc",
    ):
        assert leaked not in cleaned, leaked


def test_useful_context_survives() -> None:
    cleaned = scrub_event(_event())
    assert cleaned["request"]["method"] == "POST"
    assert cleaned["request"]["url"] == "https://api.terratrix.io/api/v1/risk-report"
    assert cleaned["request"]["headers"]["Content-Type"] == "application/json"
    assert cleaned["user"] == {"id": "usr_1"}
    assert cleaned["extra"]["cell_id"] == "87a5a8d4effffff"
    assert cleaned["tags"]["route"] == "/api/v1/risk-report"
    assert cleaned["exception"]["values"][0]["type"] == "ValueError"
    assert cleaned["exception"]["values"][0]["stacktrace"]["frames"][0]["function"] == "locate"
    assert "vars" not in cleaned["exception"]["values"][0]["stacktrace"]["frames"][0]


def test_request_body_cookies_and_query_are_dropped() -> None:
    request = scrub_event(_event())["request"]
    assert "data" not in request
    assert "cookies" not in request
    assert "query_string" not in request


def test_strings() -> None:
    assert scrub_string(f"latitude: {LAT}") == f"latitude: {REDACTED}"
    assert scrub_string(f'{{"longitude": {LNG}, "crop_type": "maize"}}') == (
        f'{{"longitude": {REDACTED}, "crop_type": "maize"}}'
    )
    assert scrub_string("at 12.123456, -8.654321 now") == f"at {REDACTED} now"
    assert scrub_string("+234 803 123 4567") == REDACTED
    assert scrub_string("call 0803-123-4567 today") == f"call {REDACTED} today"
    assert scrub_string("version 1.2.3 took 12.5 ms in cell 87a5a8d4effffff") == (
        "version 1.2.3 took 12.5 ms in cell 87a5a8d4effffff"
    )


def test_breadcrumbs_are_scrubbed() -> None:
    crumb = {
        "category": "httplib",
        "message": f"GET latitude={LAT}",
        "data": {"url": f"https://x.example/a?longitude={LNG}", "status_code": 200},
    }
    cleaned = scrub_breadcrumb(crumb)
    assert LAT not in json.dumps(cleaned)
    assert LNG not in json.dumps(cleaned)
    assert cleaned["data"]["status_code"] == 200


def test_scrubbing_never_drops_the_event() -> None:
    assert scrub_event({}) == {}
    assert scrub_event({"exception": {"values": None}, "user": "odd"}) is not None


def test_init_is_off_without_a_dsn_and_safe_with_one() -> None:
    assert init_sentry(Settings(env=Environment.TEST)) is False
    assert init_sentry(
        Settings(env=Environment.TEST, sentry_dsn=SecretStr("https://k@o0.ingest.sentry.io/1"))
    )
    import sentry_sdk

    client = sentry_sdk.get_client()
    assert client.options["send_default_pii"] is False
    assert client.options["include_local_variables"] is False
    assert client.options["max_request_body_size"] == "never"
    assert client.options["before_send"] is scrub_event
    sentry_sdk.init()  # turn it off again for the other tests
