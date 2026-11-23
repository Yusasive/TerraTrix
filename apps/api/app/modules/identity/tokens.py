"""Access JWTs (RS256, 15 min) and opaque one-time tokens (ARCHITECTURE §12.1, §12.3)."""

from __future__ import annotations

import base64
import binascii
import hashlib
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt
import structlog
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives.asymmetric.types import PrivateKeyTypes

from app.core.config import Settings

ALGORITHM = "RS256"

log = structlog.get_logger(__name__)


class SigningKeyMissingError(RuntimeError):
    pass


_PEM = re.compile(r"-----BEGIN ([A-Z ]+)-----(.*?)-----END \1-----", re.DOTALL)


def _clean(text: str) -> str:
    return text.strip().strip("\"'").replace("\\n", "\n").replace("\\r", "").strip()


def normalize_pem(text: str) -> bytes:
    """Rebuild a PEM block that lost its line breaks in an environment variable.

    Dashboards and single-line inputs turn the newlines into spaces, keep literal "\\n", or add
    quotes. The base64 body is the same in every case, so take it out and re-wrap it at 64
    characters. Raises ValueError (never echoing the key) when no PEM block is found.
    """
    cleaned = _clean(text)
    match = _PEM.search(cleaned)
    if match is None:
        raise ValueError(_describe(cleaned))
    label, body = match.group(1), "".join(match.group(2).split())
    try:
        base64.b64decode(body, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("the text between BEGIN and END is not valid base64") from exc
    lines = [body[i : i + 64] for i in range(0, len(body), 64)]
    return (
        "\n".join([f"-----BEGIN {label}-----", *lines, f"-----END {label}-----"]) + "\n"
    ).encode()


def _describe(cleaned: str) -> str:
    """What the value looks like, for the error message. Never includes any of the value."""
    size = f"{len(cleaned)} characters"
    if not cleaned:
        return "the value is empty"
    if cleaned.startswith("v1:") or re.fullmatch(r"(v\d+:[0-9a-f]{64},?)+", cleaned):
        return f"it looks like TT_COORDS_KEYS, not the signing key ({size})"
    if "-----BEGIN" in cleaned and "-----END" not in cleaned:
        return (
            f"the BEGIN line is there but the END line is missing ({size}): the value was cut off, "
            "usually at the first line break"
        )
    if "-----END" in cleaned and "-----BEGIN" not in cleaned:
        return f"the END line is there but the BEGIN line is missing ({size})"
    return f"it is neither a PEM block nor a single line of base64 ({size})"


def load_signing_key(text: str) -> PrivateKeyTypes:
    """The private key from TT_JWT_PRIVATE_KEY, as a PEM block or as one line of base64.

    The one-line form (the PEM body without its BEGIN/END lines and line breaks) is what
    scripts/render_secrets.py prints, because it survives any single-line input box.
    """
    cleaned = _clean(text)
    if "-----" in cleaned:
        return serialization.load_pem_private_key(normalize_pem(cleaned), password=None)
    compact = "".join(cleaned.split())
    try:
        der = base64.b64decode(compact, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError(_describe(cleaned)) from None
    if not compact.startswith("MII"):
        raise ValueError(_describe(cleaned))
    return serialization.load_der_private_key(der, password=None)


@dataclass(frozen=True)
class JwtKeys:
    private_pem: bytes
    public_pem: bytes

    @classmethod
    def from_settings(cls, settings: Settings) -> JwtKeys:
        private: PrivateKeyTypes | None = None
        if settings.jwt_private_key is not None:
            try:
                private = load_signing_key(settings.jwt_private_key.get_secret_value())
            except ValueError as exc:
                # Say what is wrong without printing any part of the key.
                problem = (
                    f"TT_JWT_PRIVATE_KEY is not a readable private key: {exc}. Run "
                    "scripts/render_secrets.py and paste its one-line TT_JWT_PRIVATE_KEY value"
                )
                if not settings.jwt_ephemeral_key:
                    raise SigningKeyMissingError(problem) from exc
                log.warning("jwt_key_ignored", reason=str(exc))
        if private is None:
            if settings.is_deployed and not settings.jwt_ephemeral_key:
                raise SigningKeyMissingError(
                    "TT_JWT_PRIVATE_KEY must be set when deployed "
                    "(or TT_JWT_EPHEMERAL_KEY=true on a demo stack)"
                )
            if settings.is_deployed:
                log.warning("jwt_key_generated_at_startup")
            # A fresh key for this process. Local runs, tests and demo stacks.
            private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        if not isinstance(private, rsa.RSAPrivateKey):
            raise SigningKeyMissingError("TT_JWT_PRIVATE_KEY must be an RSA private key")
        return cls(
            private_pem=private.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ),
            public_pem=private.public_key().public_bytes(
                serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
            ),
        )


@dataclass(frozen=True)
class AccessClaims:
    user_id: str
    org_id: str
    role: str


def issue_access_token(
    keys: JwtKeys, settings: Settings, claims: AccessClaims, *, now: datetime | None = None
) -> str:
    issued = now or datetime.now(UTC)
    payload = {
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "sub": claims.user_id,
        "org_id": claims.org_id,
        "role": claims.role,
        "iat": issued,
        "exp": issued + timedelta(seconds=settings.access_token_ttl_seconds),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, keys.private_pem, algorithm=ALGORITHM)


def decode_access_token(keys: JwtKeys, settings: Settings, token: str) -> AccessClaims:
    """Raise jwt.PyJWTError if the token is invalid, expired or not ours."""
    payload = jwt.decode(
        token,
        keys.public_pem,
        algorithms=[ALGORITHM],
        audience=settings.jwt_audience,
        issuer=settings.jwt_issuer,
        options={"require": ["exp", "iat", "sub", "aud", "iss"]},
    )
    return AccessClaims(user_id=payload["sub"], org_id=payload["org_id"], role=payload["role"])


def new_opaque_token() -> tuple[str, bytes]:
    """A random token for the client and the SHA-256 that is stored instead of it."""
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def hash_token(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()
