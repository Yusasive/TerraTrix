"""Password hashing and policy (TRD §25: Argon2id, at least 10 characters, breach check)."""

from __future__ import annotations

import hashlib

import httpx
import structlog
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

log = structlog.get_logger(__name__)

MIN_LENGTH = 10
MAX_LENGTH = 128  # bounds Argon2 work per request

# argon2-cffi defaults are the RFC 9106 low-memory Argon2id profile.
_hasher = PasswordHasher()

# Verified against when the email is unknown, so a login takes the same time
# whether or not the account exists.
_DUMMY_HASH = _hasher.hash("timing-equaliser-never-a-real-password")

HIBP_RANGE_URL = "https://api.pwnedpasswords.com/range/"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def policy_problem(password: str, email: str) -> str | None:
    """Why `password` is not acceptable, or None."""
    if len(password) < MIN_LENGTH:
        return f"Use at least {MIN_LENGTH} characters."
    if len(password) > MAX_LENGTH:
        return f"Use at most {MAX_LENGTH} characters."
    if password.strip().lower() == email.strip().lower():
        return "Do not use your email address as your password."
    return None


async def is_breached(password: str, client: httpx.AsyncClient) -> bool:
    """Have I Been Pwned range check (k-anonymity: only 5 hex characters are sent).

    Fails open: if the service cannot be reached, the password is accepted and
    the failure is logged, so an outage never blocks sign-up.
    """
    digest = hashlib.sha1(password.encode(), usedforsecurity=False).hexdigest().upper()
    prefix, suffix = digest[:5], digest[5:]
    try:
        resp = await client.get(
            HIBP_RANGE_URL + prefix, headers={"Add-Padding": "true"}, timeout=3.0
        )
        resp.raise_for_status()
    except httpx.HTTPError as exc:
        log.warning("breach_check_unavailable", error=type(exc).__name__)
        return False
    for line in resp.text.splitlines():
        candidate, _, count = line.partition(":")
        if candidate == suffix and count.strip() not in ("", "0"):
            return True
    return False
