"""A deployed API reports every bad setting at once, not one per failed deploy."""

from __future__ import annotations

import os

import pytest
from pydantic import SecretStr

from app.core.config import Settings
from app.main import ConfigurationError, create_app

RING = f"v1:{os.urandom(32).hex()}"


def test_every_problem_is_listed_together() -> None:
    settings = Settings(
        env="staging", jwt_private_key=SecretStr("x" * 64), coords_keys=SecretStr("abc")
    )
    with pytest.raises(ConfigurationError) as info:
        create_app(settings)
    message = str(info.value)
    assert "TT_JWT_PRIVATE_KEY" in message
    assert "TT_COORDS_KEYS" in message
    assert "TT_EMAIL_FROM" in message
    assert "x" * 20 not in message  # never echoes a secret


def test_a_demo_stack_with_its_settings_starts() -> None:
    settings = Settings(
        env="staging",
        jwt_ephemeral_key=True,
        coords_keys=SecretStr(f'"{RING}"'),  # quotes from a careless paste are tolerated
        email_from="TerraTrix <no-reply@example.com>",
        smtp_host="in-v3.mailjet.com",
        smtp_port=2525,
    )
    assert create_app(settings) is not None


def test_a_bare_coordinate_key_is_accepted_as_v1() -> None:
    from app.modules.privacy.crypto import parse_key_ring

    key = os.urandom(32).hex()
    assert parse_key_ring(key) == [("v1", bytes.fromhex(key))]


def test_a_wrong_coordinate_ring_is_described_not_shown() -> None:
    from app.modules.privacy.crypto import parse_key_ring

    with pytest.raises(ValueError, match="got 20 characters without a ':'") as info:
        parse_key_ring("not-a-key-ring-value")
    assert "not-a-key" not in str(info.value)
