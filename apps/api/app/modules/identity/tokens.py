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
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core.config import Settings

ALGORITHM = "RS256"


class SigningKeyMissingError(RuntimeError):
    pass


_PEM = re.compile(r"-----BEGIN ([A-Z ]+)-----(.*?)-----END \1-----", re.DOTALL)


def normalize_pem(text: str) -> bytes:
    """Rebuild a PEM block that lost its line breaks in an environment variable.

    Dashboards and single-line inputs turn the newlines into spaces, keep literal "\\n", or add
    quotes. The base64 body is the same in every case, so take it out and re-wrap it at 64
    characters. Raises ValueError (never echoing the key) when no PEM block is found.
    """
    cleaned = text.strip().strip("\"'").replace("\\n", "\n").replace("\\r", "")
    match = _PEM.search(cleaned)
    if match is None:
        raise ValueError("no -----BEGIN ...----- / -----END ...----- block found")
    label, body = match.group(1), "".join(match.group(2).split())
    try:
        base64.b64decode(body, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("the text between BEGIN and END is not valid base64") from exc
    lines = [body[i : i + 64] for i in range(0, len(body), 64)]
    return (
        "\n".join([f"-----BEGIN {label}-----", *lines, f"-----END {label}-----"]) + "\n"
    ).encode()


@dataclass(frozen=True)
class JwtKeys:
    private_pem: bytes
    public_pem: bytes

    @classmethod
    def from_settings(cls, settings: Settings) -> JwtKeys:
        if settings.jwt_private_key is not None:
            try:
                private = serialization.load_pem_private_key(
                    normalize_pem(settings.jwt_private_key.get_secret_value()), password=None
                )
            except ValueError as exc:
                # Say what is wrong without printing any part of the key.
                raise SigningKeyMissingError(
                    f"TT_JWT_PRIVATE_KEY is not a readable PEM private key ({exc}). Paste the whole "
                    "block from scripts/render_secrets.py, including the BEGIN and END lines."
                ) from exc
        elif not settings.is_deployed:
            # Local and test runs: a fresh key per process. Tokens do not survive a restart.
            private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        else:
            raise SigningKeyMissingError("TT_JWT_PRIVATE_KEY must be set when deployed")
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
