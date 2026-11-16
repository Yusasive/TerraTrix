"""KMS key provider for exact coordinates (M1-C5), checked with botocore's Stubber.

The stubber validates every request against the real KMS service model, so a wrong
parameter name or type fails here instead of in AWS.
"""

from __future__ import annotations

import json

import boto3
import pytest
from botocore.exceptions import ClientError
from botocore.stub import ANY, Stubber
from cryptography.exceptions import InvalidTag

from app.core.config import Environment, Settings
from app.main import default_cipher
from app.modules.privacy.crypto import CoordinateCipher, KmsKeyProvider

KEY_ARN = "arn:aws:kms:af-south-1:111122223333:key/11111111-2222-3333-4444-555555555555"


def _client() -> boto3.client:  # type: ignore[valid-type]
    return boto3.client(
        "kms",
        region_name="af-south-1",
        aws_access_key_id="test",
        aws_secret_access_key="test",
    )


def test_wrap_and_unwrap_bind_the_encryption_context() -> None:
    client = _client()
    cipher = CoordinateCipher(KmsKeyProvider(KEY_ARN, client))
    context = {"org_id": "org_1", "purpose": "coords", "report_id": "rpt_1"}
    with Stubber(client) as stub:
        # The data key is random, so any plaintext is accepted; the context must be exact.
        stub.add_response(
            "encrypt",
            {"CiphertextBlob": b"wrapped-key", "KeyId": KEY_ARN},
            {"KeyId": KEY_ARN, "Plaintext": ANY, "EncryptionContext": context},
        )
        sealed = cipher.seal("org_1", "rpt_1", 12.000123, 8.520456)
        stub.assert_no_pending_responses()
    assert sealed.dek_enc == b"wrapped-key"
    assert sealed.key_ref == KEY_ARN  # rows record which key wrapped them
    assert b"12.000123" not in sealed.coords_enc  # the coordinates are encrypted locally


def test_open_round_trips_through_kms() -> None:
    client = _client()
    provider = KmsKeyProvider(KEY_ARN, client)
    cipher = CoordinateCipher(provider)
    captured: dict[str, bytes] = {}

    with Stubber(client) as stub:
        stub.add_response("encrypt", {"CiphertextBlob": b"wrapped"}, None)
        # Capture the data key KMS was asked to wrap, to hand it back on decrypt.
        original = client.encrypt

        def spy(**kwargs: object) -> dict[str, bytes]:
            captured["key"] = kwargs["Plaintext"]  # type: ignore[assignment]
            return original(**kwargs)  # type: ignore[no-any-return]

        client.encrypt = spy  # type: ignore[method-assign]
        sealed = cipher.seal("org_1", "rpt_1", 9.0765, 7.3986)
        stub.add_response(
            "decrypt",
            {"Plaintext": captured["key"], "KeyId": KEY_ARN},
            {
                "KeyId": KEY_ARN,
                "CiphertextBlob": b"wrapped",
                "EncryptionContext": {
                    "org_id": "org_1",
                    "purpose": "coords",
                    "report_id": "rpt_1",
                },
            },
        )
        assert cipher.open("org_1", "rpt_1", sealed) == (9.0765, 7.3986)
        stub.assert_no_pending_responses()


def test_a_different_report_cannot_open_the_ciphertext() -> None:
    """Even if KMS handed back the key, the local AES-GCM context must not match."""
    client = _client()
    cipher = CoordinateCipher(KmsKeyProvider(KEY_ARN, client))
    captured: dict[str, bytes] = {}
    with Stubber(client) as stub:
        stub.add_response("encrypt", {"CiphertextBlob": b"wrapped"}, None)
        original = client.encrypt

        def spy(**kwargs: object) -> dict[str, bytes]:
            captured["key"] = kwargs["Plaintext"]  # type: ignore[assignment]
            return original(**kwargs)  # type: ignore[no-any-return]

        client.encrypt = spy  # type: ignore[method-assign]
        sealed = cipher.seal("org_1", "rpt_1", 9.0, 7.0)
        stub.add_response("decrypt", {"Plaintext": captured["key"]}, None)
        with pytest.raises(InvalidTag):
            cipher.open("org_1", "rpt_OTHER", sealed)


def test_kms_refusal_surfaces_as_an_error_not_a_weak_fallback() -> None:
    client = _client()
    cipher = CoordinateCipher(KmsKeyProvider(KEY_ARN, client))
    with Stubber(client) as stub:
        stub.add_client_error("encrypt", service_error_code="AccessDeniedException")
        with pytest.raises(ClientError):
            cipher.seal("org_1", "rpt_1", 12.0, 8.5)


def test_encryption_context_is_all_strings() -> None:
    context = json.dumps({"org_id": "o", "purpose": "coords", "report_id": "r"}).encode()
    assert KmsKeyProvider._encryption_context(context) == {
        "org_id": "o",
        "purpose": "coords",
        "report_id": "r",
    }


def test_deployed_environment_requires_a_kms_key() -> None:
    staging = Settings(env=Environment.STAGING, jwt_private_key="x")  # type: ignore[arg-type]
    with pytest.raises(RuntimeError, match="needs KMS"):
        default_cipher(staging)


def test_deployed_environment_uses_kms_when_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_DEFAULT_REGION", "af-south-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    staging = Settings(
        env=Environment.STAGING,
        jwt_private_key="x",  # type: ignore[arg-type]
        coords_kms_key_id=KEY_ARN,
    )
    cipher = default_cipher(staging)
    assert isinstance(cipher.provider, KmsKeyProvider)
    assert cipher.provider.key_ref == KEY_ARN
