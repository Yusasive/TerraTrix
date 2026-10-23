"""Structured JSON logging with mandatory redaction (TRD §26.2, ARCHITECTURE §18.2).

Exact farm coordinates and client references are personal data. They must never
reach logs, so redaction is a processor in the logging pipeline itself rather
than something each call site has to remember.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Mapping, MutableMapping
from typing import Any

import structlog

REDACTED = "[REDACTED]"

# Matched case-insensitively against keys at any nesting depth.
SENSITIVE_KEYS = frozenset(
    {
        "latitude",
        "longitude",
        "lat",
        "lng",
        "lon",
        "coords",
        "coordinates",
        "client_reference",
        "authorization",
        "password",
        "refresh_token",
        "access_token",
        "api_key",
        "secret",
        "cookie",
        "set-cookie",
    }
)


def redact(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {
            k: REDACTED if str(k).lower() in SENSITIVE_KEYS else redact(v) for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return type(value)(redact(v) for v in value)
    return value


def redaction_processor(
    _logger: Any, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    redacted: MutableMapping[str, Any] = redact(event_dict)
    return redacted


def configure_logging(level: str = "INFO", json: bool = True) -> None:
    renderer: structlog.typing.Processor = (
        structlog.processors.JSONRenderer()
        if json
        else structlog.dev.ConsoleRenderer(colors=sys.stderr.isatty())
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.format_exc_info,
            redaction_processor,  # last before rendering: nothing bypasses it
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level)),
        cache_logger_on_first_use=True,
    )
    # Uvicorn's own access log would print raw query strings; we emit our own.
    logging.getLogger("uvicorn.access").disabled = True


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    logger: structlog.stdlib.BoundLogger = structlog.get_logger(name)
    return logger
