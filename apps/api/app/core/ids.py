"""Prefixed ULIDs (TRD §20.1, ARCHITECTURE §11.6), e.g. rpt_01JBF4Q8X2M7K3N9P5R6T8V0W1."""

from __future__ import annotations

from enum import StrEnum

from ulid import ULID


class IdPrefix(StrEnum):
    REPORT = "rpt"
    BATCH = "bat"
    ORGANIZATION = "org"
    USER = "usr"
    API_KEY = "key"
    POLICY = "pol"
    WEBHOOK = "whk"
    DELIVERY = "dlv"
    REQUEST = "req"
    REFRESH_TOKEN = "rtk"  # noqa: S105 - an ID prefix, not a secret


def new_id(prefix: IdPrefix) -> str:
    return f"{prefix.value}_{ULID()}"


def has_prefix(value: str, prefix: IdPrefix) -> bool:
    head, sep, tail = value.partition("_")
    return sep == "_" and head == prefix.value and len(tail) == 26
