"""Versioned key ring for exact coordinates (M1-C5)."""

from __future__ import annotations

import os

import pytest
from cryptography.exceptions import InvalidTag
from pydantic import SecretStr

from app.core.config import Environment, Settings
from app.main import default_cipher
from app.modules.privacy.crypto import CoordinateCipher, KeyRingProvider, parse_key_ring

K1, K2 = os.urandom(32).hex(), os.urandom(32).hex()


def test_round_trip_and_the_wrapped_key_names_its_key() -> None:
    cipher = CoordinateCipher(KeyRingProvider.from_spec(f"v1:{K1}"))
    sealed = cipher.seal("org_1", "rpt_1", 12.000123, 8.520456)
    assert sealed.key_ref == "ring:v1"
    assert sealed.dek_enc[1 : 1 + sealed.dek_enc[0]] == b"v1"
    assert cipher.open("org_1", "rpt_1", sealed) == (12.000123, 8.520456)
    assert b"12.000123" not in sealed.coords_enc


def test_rotation_new_reports_use_the_newest_key_and_old_ones_still_open() -> None:
    old = CoordinateCipher(KeyRingProvider.from_spec(f"v1:{K1}"))
    before = old.seal("org_1", "rpt_old", 9.0765, 7.3986)
    rotated = CoordinateCipher(KeyRingProvider.from_spec(f"v1:{K1},v2:{K2}"))
    after = rotated.seal("org_1", "rpt_new", 6.5244, 3.3792)
    assert after.key_ref == "ring:v2"
    assert rotated.open("org_1", "rpt_old", before) == (9.0765, 7.3986)  # wrapped under v1
    assert rotated.open("org_1", "rpt_new", after) == (6.5244, 3.3792)
    # A deployment that dropped v2 cannot open reports wrapped under it, and says why.
    with pytest.raises(KeyError, match="'v2'"):
        old.open("org_1", "rpt_new", after)


def test_a_ciphertext_cannot_move_to_another_report_or_organization() -> None:
    cipher = CoordinateCipher(KeyRingProvider.from_spec(f"v1:{K1}"))
    sealed = cipher.seal("org_1", "rpt_1", 12.0, 8.5)
    with pytest.raises(InvalidTag):
        cipher.open("org_1", "rpt_2", sealed)
    with pytest.raises(InvalidTag):
        cipher.open("org_2", "rpt_1", sealed)


def test_a_different_key_cannot_open_it() -> None:
    sealed = CoordinateCipher(KeyRingProvider.from_spec(f"v1:{K1}")).seal("o", "r", 1.0, 2.0)
    impostor = CoordinateCipher(KeyRingProvider.from_spec(f"v1:{K2}"))
    with pytest.raises(InvalidTag):
        impostor.open("o", "r", sealed)


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        ("", "empty"),
        ("v1", "look like"),
        (f"v1:{'ab' * 31}", "32 bytes"),
        ("v1:" + "zz" * 32, "hexadecimal"),
        ("v1:" + "00" * 32, "all zeros"),
        (f"v1:{K1},v1:{K2}", "twice"),
        (f"{'x' * 40}:{K1}", "look like"),
    ],
)
def test_bad_key_rings_are_rejected(spec: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_key_ring(spec)


def test_deployed_environment_requires_a_key_ring() -> None:
    staging = Settings(env=Environment.STAGING, jwt_private_key=SecretStr("x"))
    with pytest.raises(RuntimeError, match="needs a key ring"):
        default_cipher(staging)


def test_deployed_environment_uses_the_ring_and_never_the_default_key() -> None:
    staging = Settings(
        env=Environment.STAGING,
        jwt_private_key=SecretStr("x"),
        coords_keys=SecretStr(f"v1:{K1}"),
    )
    cipher = default_cipher(staging)
    assert isinstance(cipher.provider, KeyRingProvider)
    assert cipher.provider.key_ref == "ring:v1"
    zeros = Settings(
        env=Environment.STAGING,
        jwt_private_key=SecretStr("x"),
        coords_keys=SecretStr("v1:" + "00" * 32),
    )
    with pytest.raises(ValueError, match="all zeros"):
        default_cipher(zeros)
