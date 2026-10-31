"""Sentry error reporting with mandatory scrubbing (TRD §26.2, ARCHITECTURE §18.2).

Exact farm coordinates, client references, credentials and contact details are personal
data or secrets. They must not reach a third party, so every event and breadcrumb passes
through `scrub_event` / `scrub_breadcrumb` before sending, and the SDK is configured not
to collect the riskiest sources (request bodies, stack-frame local variables) at all.
The scrubber is a second line of defence, not the first.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

import sentry_sdk

from app.core.config import Settings
from app.core.logging import REDACTED, SENSITIVE_KEYS

# Header and field names beyond the log redaction list.
_EXTRA_KEYS = frozenset(
    {"x-api-key", "x-forwarded-for", "bvn", "nin", "phone", "msisdn", "email", "dob", "address"}
)
_KEYS = SENSITIVE_KEYS | _EXTRA_KEYS
_KEY_ALTERNATION = "|".join(sorted((re.escape(k) for k in _KEYS), key=len, reverse=True))

# key=value, key: value and "key": "value" inside free text, query strings and JSON.
_KEY_VALUE = re.compile(
    rf"""(?P<key>["']?\b(?:{_KEY_ALTERNATION})\b["']?\s*[:=]\s*)(?P<value>"[^"]*"|'[^']*'|[^\s&,;}}\])]+)""",
    re.IGNORECASE,
)
_BEARER = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+", re.IGNORECASE)
_API_KEY = re.compile(r"\btt_(?:live|test)_[A-Za-z0-9_-]+")
_JWT = re.compile(r"\beyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]*")
_COORD_PAIR = re.compile(r"(?<![\d.])-?\d{1,3}\.\d{3,}\s*,\s*-?\d{1,3}\.\d{3,}(?![\d])")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE = re.compile(r"(?<!\d)(?:\+?234|0)[\s-]?[789][01](?:[\s-]?\d){8}(?!\d)")
_ELEVEN_DIGITS = re.compile(r"(?<!\d)\d{11}(?!\d)")


def scrub_string(text: str) -> str:
    """Remove secrets and personal data from free text."""
    text = _KEY_VALUE.sub(lambda m: f"{m['key']}{REDACTED}", text)
    for pattern in (_BEARER, _API_KEY, _JWT, _COORD_PAIR, _EMAIL, _PHONE, _ELEVEN_DIGITS):
        text = pattern.sub(REDACTED, text)
    return text


def scrub_value(value: Any) -> Any:
    """Scrub strings at any depth; replace values stored under sensitive keys."""
    if isinstance(value, str):
        return scrub_string(value)
    if isinstance(value, Mapping):
        return {
            k: REDACTED if str(k).lower() in _KEYS else scrub_value(v) for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return type(value)(scrub_value(v) for v in value)
    return value


def _strip_query(url: str) -> str:
    return url.split("?", 1)[0]


def scrub_event(event: dict[str, Any], hint: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """`before_send`: never drops an event, always returns it cleaned."""
    request = event.get("request")
    if isinstance(request, dict):
        for field in ("data", "cookies", "query_string"):
            request.pop(field, None)
        if isinstance(request.get("url"), str):
            request["url"] = _strip_query(request["url"])
    user = event.get("user")
    if isinstance(user, dict):  # keep an opaque id so errors can be grouped by user
        event["user"] = {"id": user["id"]} if "id" in user else {}
    for exception in (event.get("exception") or {}).get("values") or []:
        for frame in (exception.get("stacktrace") or {}).get("frames") or []:
            frame.pop("vars", None)
    cleaned: dict[str, Any] = scrub_value(event)
    return cleaned


def scrub_breadcrumb(
    crumb: dict[str, Any], hint: Mapping[str, Any] | None = None
) -> dict[str, Any]:
    """`before_breadcrumb`: breadcrumbs carry URLs and log lines."""
    data = crumb.get("data")
    if isinstance(data, dict) and isinstance(data.get("url"), str):
        data["url"] = _strip_query(data["url"])
    cleaned: dict[str, Any] = scrub_value(crumb)
    return cleaned


def init_sentry(settings: Settings) -> bool:
    """Start Sentry if a DSN is configured. Returns whether it was started."""
    if settings.sentry_dsn is None:
        return False
    sentry_sdk.init(
        dsn=settings.sentry_dsn.get_secret_value(),
        environment=settings.env.value,
        release=settings.release,
        send_default_pii=False,
        include_local_variables=False,
        max_request_body_size="never",
        traces_sample_rate=0.0,
        before_send=scrub_event,  # type: ignore[arg-type]
        before_breadcrumb=scrub_breadcrumb,  # type: ignore[arg-type]
    )
    return True
