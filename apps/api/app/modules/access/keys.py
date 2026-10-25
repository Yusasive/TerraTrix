"""API key format (ARCHITECTURE §12.4): tt_{env}_{base62(32 random bytes)}."""

from __future__ import annotations

import hashlib
import secrets
from typing import Literal

Environment = Literal["live", "test"]

_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
PREFIX_LENGTH = 12  # e.g. "tt_live_8f3k": enough to recognize a key, not to use it


def _base62(data: bytes) -> str:
    n = int.from_bytes(data, "big")
    out = []
    while n:
        n, rem = divmod(n, 62)
        out.append(_ALPHABET[rem])
    return "".join(reversed(out)).rjust(43, "0")  # 32 bytes need at most 43 digits


def generate_key(environment: Environment) -> tuple[str, str, bytes]:
    """Returns (full key shown once, display prefix, SHA-256 stored)."""
    key = f"tt_{environment}_{_base62(secrets.token_bytes(32))}"
    return key, key[:PREFIX_LENGTH], key_hash(key)


def key_hash(key: str) -> bytes:
    return hashlib.sha256(key.encode()).digest()


def looks_like_key(token: str) -> Environment | None:
    for env in ("live", "test"):
        if token.startswith(f"tt_{env}_") and len(token) == len(f"tt_{env}_") + 43:
            return env
    return None
