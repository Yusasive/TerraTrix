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
        SigningKeyMissingError, match="TT_JWT_PRIVATE_KEY is not a readable private key"
    ) as info:
        _keys(value)
    assert "MIIE" not in str(info.value)


def test_truncated_key_is_reported_not_crashed(pem: str) -> None:
    lines = pem.splitlines()
    truncated = "\n".join(lines[:5] + lines[-1:])  # BEGIN, a few body lines, END
    with pytest.raises(SigningKeyMissingError):
        _keys(truncated)


def test_one_line_key_from_the_secrets_script_loads(pem: str) -> None:
    import importlib.util
    from pathlib import Path

    script = Path(__file__).resolve().parents[3] / "scripts" / "render_secrets.py"
    spec = importlib.util.spec_from_file_location("render_secrets", script)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    one_line = module.jwt_private_key()
    assert "\n" not in one_line
    assert one_line.startswith("MII")
    assert _keys(one_line).public_pem.startswith(b"-----BEGIN PUBLIC KEY-----")


def test_pem_body_alone_on_one_line_loads(pem: str) -> None:
    body = "".join(pem.splitlines()[1:-1])
    assert _keys(body).public_pem == _keys(pem).public_pem


@pytest.mark.parametrize(
    ("value", "explains"),
    [
        pytest.param(
            "-----BEGIN PRIVATE KEY-----", "END line is missing", id="cut at first line break"
        ),
        pytest.param(
            "v1:" + "ab" * 32, "looks like TT_COORDS_KEYS", id="coords ring in the wrong field"
        ),
        pytest.param("   ", "empty", id="blank"),
        pytest.param("hello world", "neither a PEM block nor", id="something else"),
    ],
)
def test_wrong_values_say_what_is_wrong(value: str, explains: str) -> None:
    with pytest.raises(SigningKeyMissingError, match=explains):
        _keys(value)


def test_first_line_only_of_a_real_key_is_reported_as_cut_off(pem: str) -> None:
    first_line = pem.splitlines()[0]
    with pytest.raises(SigningKeyMissingError, match="cut off"):
        _keys(first_line)


def test_demo_stack_generates_its_own_key() -> None:
    keys = JwtKeys.from_settings(Settings(env="staging", jwt_ephemeral_key=True))
    assert keys.public_pem.startswith(b"-----BEGIN PUBLIC KEY-----")


def test_demo_stack_ignores_an_unreadable_key_instead_of_crashing() -> None:
    bad = SecretStr("x" * 64)  # what a wrong paste looked like on Render
    keys = JwtKeys.from_settings(
        Settings(env="staging", jwt_ephemeral_key=True, jwt_private_key=bad)
    )
    assert keys.public_pem.startswith(b"-----BEGIN PUBLIC KEY-----")


def test_demo_stack_still_uses_a_readable_key(pem: str) -> None:
    keys = JwtKeys.from_settings(
        Settings(env="staging", jwt_ephemeral_key=True, jwt_private_key=SecretStr(pem))
    )
    assert keys.public_pem == _keys(pem).public_pem


def test_deployed_without_a_key_or_the_demo_switch_refuses_to_start() -> None:
    with pytest.raises(SigningKeyMissingError, match="TT_JWT_EPHEMERAL_KEY"):
        JwtKeys.from_settings(Settings(env="staging"))
