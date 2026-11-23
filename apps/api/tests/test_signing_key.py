"""TT_JWT_PRIVATE_KEY survives the ways a dashboard mangles a multi-line PEM value."""

from __future__ import annotations

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from pydantic import SecretStr

from app.core.config import Settings
from app.modules.identity.tokens import JwtKeys, SigningKeyMissingError, normalize_pem


@pytest.fixture(scope="module")
def pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()


def _keys(value: str) -> JwtKeys:
    return JwtKeys.from_settings(Settings(env="staging", jwt_private_key=SecretStr(value)))


@pytest.mark.parametrize(
    "mangle",
    [
        pytest.param(lambda p: p, id="as generated"),
        pytest.param(lambda p: p.replace("\n", " "), id="newlines became spaces"),
        pytest.param(lambda p: p.replace("\n", ""), id="newlines removed"),
        pytest.param(lambda p: p.replace("\n", "\\n"), id="literal backslash-n"),
        pytest.param(lambda p: p.replace("\n", "\r\n"), id="windows line endings"),
        pytest.param(lambda p: f'"{p}"', id="wrapped in quotes"),
        pytest.param(lambda p: f"  \n{p}\n\n", id="extra whitespace"),
    ],
)
def test_mangled_key_still_loads_to_the_same_key(pem: str, mangle: object) -> None:
    original = _keys(pem).public_pem
    assert callable(mangle)
    assert _keys(mangle(pem)).public_pem == original


def test_normalized_pem_has_64_character_lines(pem: str) -> None:
    lines = normalize_pem(pem.replace("\n", " ")).decode().splitlines()
    assert lines[0] == "-----BEGIN PRIVATE KEY-----"
    assert lines[-1] == "-----END PRIVATE KEY-----"
    assert all(len(line) <= 64 for line in lines[1:-1])


@pytest.mark.parametrize(
    "value",
    [
        pytest.param("not a key at all", id="no PEM block"),
        pytest.param(
            "-----BEGIN PRIVATE KEY-----\nMIIE%%%\n-----END PRIVATE KEY-----", id="bad base64"
        ),
    ],
)
def test_broken_key_fails_with_a_clear_message_that_hides_the_key(value: str) -> None:
    with pytest.raises(
        SigningKeyMissingError, match="TT_JWT_PRIVATE_KEY is not a readable PEM"
    ) as info:
        _keys(value)
    assert "MIIE" not in str(info.value)


def test_truncated_key_is_reported_not_crashed(pem: str) -> None:
    lines = pem.splitlines()
    truncated = "\n".join(lines[:5] + lines[-1:])  # BEGIN, a few body lines, END
    with pytest.raises(SigningKeyMissingError):
        _keys(truncated)
