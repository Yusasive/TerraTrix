"""Personal identifier detection (ARCHITECTURE §18.4).

Farmers' identities must never reach TerraTrix: client_reference is for the
lender's own loan or application number. Detected values are never echoed back.
"""

from __future__ import annotations

import re

_SEPARATORS = re.compile(r"[\s\-./()]")
_ELEVEN_DIGITS = re.compile(r"(?<!\d)\d{11}(?!\d)")  # BVN or NIN
_PHONE = re.compile(r"(?<!\d)(?:\+?234|0)[789][01]\d{8}(?!\d)")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")

PII_COLUMN_NAMES = frozenset(
    {
        "name",
        "firstname",
        "surname",
        "lastname",
        "phone",
        "msisdn",
        "bvn",
        "nin",
        "email",
        "address",
        "dob",
    }
)


def find_pii(value: str) -> str | None:
    """The kind of personal identifier found in `value`, or None. Never returns the value."""
    if _EMAIL.search(value):
        return "an email address"
    compact = _SEPARATORS.sub("", value)
    if _PHONE.search(compact):
        return "a phone number"
    if _ELEVEN_DIGITS.search(compact):
        return "an 11-digit number (BVN or NIN)"
    return None


def is_pii_column(header: str) -> bool:
    return re.sub(r"[^a-z]", "", header.lower()) in PII_COLUMN_NAMES
