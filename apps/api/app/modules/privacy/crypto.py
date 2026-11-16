"""Envelope encryption of exact coordinates (ARCHITECTURE §18.1 to §18.3).

Each report's coordinates are encrypted with a fresh 256-bit data key (AES-256-GCM).
The data key is wrapped by a key provider and stored next to the ciphertext. The
encryption context {org_id, report_id, purpose} is bound as associated data, so a
ciphertext cannot be moved to another report or organization.

Key providers: a local master key (development and tests) and, when deployed, AWS KMS.
A deployed environment refuses to start without KMS rather than store weakly protected data.

KMS wraps each report's data key with one `Encrypt` call carrying the same encryption
context. Decision C11 proposed the Encryption SDK's data-key cache, but that cache is keyed
by context and ours includes the report id, so it could never hit; the per-report call costs
about 10 to 30 ms in region and 3 US cents per 10,000 reports, which is accepted.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Protocol

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE = 12


def _context(org_id: str, report_id: str) -> bytes:
    return json.dumps(
        {"org_id": org_id, "purpose": "coords", "report_id": report_id}, sort_keys=True
    ).encode()


class KeyProvider(Protocol):
    @property
    def key_ref(self) -> str: ...

    def wrap(self, data_key: bytes, context: bytes) -> bytes: ...

    def unwrap(self, wrapped: bytes, context: bytes) -> bytes: ...


@dataclass(frozen=True)
class LocalKeyProvider:
    """A static master key from settings. Development and tests only."""

    master_key: bytes
    key_ref: str = "local-v1"

    def __post_init__(self) -> None:
        if len(self.master_key) != 32:
            raise ValueError("the local master key must be 32 bytes")

    def wrap(self, data_key: bytes, context: bytes) -> bytes:
        nonce = os.urandom(NONCE)
        return nonce + AESGCM(self.master_key).encrypt(nonce, data_key, context)

    def unwrap(self, wrapped: bytes, context: bytes) -> bytes:
        return AESGCM(self.master_key).decrypt(wrapped[:NONCE], wrapped[NONCE:], context)


class KmsClient(Protocol):
    """The two boto3 KMS calls used (boto3 clients are untyped)."""

    def encrypt(self, **kwargs: object) -> dict[str, bytes]: ...

    def decrypt(self, **kwargs: object) -> dict[str, bytes]: ...


@dataclass(frozen=True)
class KmsKeyProvider:
    """Wraps data keys with a customer-managed KMS key, binding the encryption context.

    `key_id` is the key ARN, which doubles as the stored `key_ref`, so rows say which key
    wrapped them and a later key can be introduced without breaking old reports.
    """

    key_id: str
    client: KmsClient

    @property
    def key_ref(self) -> str:
        return self.key_id

    @staticmethod
    def _encryption_context(context: bytes) -> dict[str, str]:
        parsed = json.loads(context)
        return {str(k): str(v) for k, v in parsed.items()}

    def wrap(self, data_key: bytes, context: bytes) -> bytes:
        response = self.client.encrypt(
            KeyId=self.key_id,
            Plaintext=data_key,
            EncryptionContext=self._encryption_context(context),
        )
        return bytes(response["CiphertextBlob"])

    def unwrap(self, wrapped: bytes, context: bytes) -> bytes:
        response = self.client.decrypt(
            KeyId=self.key_id,
            CiphertextBlob=wrapped,
            EncryptionContext=self._encryption_context(context),
        )
        return bytes(response["Plaintext"])


def kms_provider(key_id: str, region: str | None = None) -> KmsKeyProvider:
    """A provider on a real boto3 client (credentials come from the task role)."""
    import boto3  # imported lazily: only deployed environments need it

    return KmsKeyProvider(key_id=key_id, client=boto3.client("kms", region_name=region))


@dataclass(frozen=True)
class SealedCoordinates:
    coords_enc: bytes
    dek_enc: bytes
    key_ref: str


class CoordinateCipher:
    def __init__(self, provider: KeyProvider) -> None:
        self.provider = provider

    def seal(
        self, org_id: str, report_id: str, latitude: float, longitude: float
    ) -> SealedCoordinates:
        context = _context(org_id, report_id)
        data_key = AESGCM.generate_key(bit_length=256)
        nonce = os.urandom(NONCE)
        plaintext = json.dumps({"lat": latitude, "lng": longitude}).encode()
        return SealedCoordinates(
            coords_enc=nonce + AESGCM(data_key).encrypt(nonce, plaintext, context),
            dek_enc=self.provider.wrap(data_key, context),
            key_ref=self.provider.key_ref,
        )

    def open(self, org_id: str, report_id: str, sealed: SealedCoordinates) -> tuple[float, float]:
        context = _context(org_id, report_id)
        data_key = self.provider.unwrap(sealed.dek_enc, context)
        plain = AESGCM(data_key).decrypt(
            sealed.coords_enc[:NONCE], sealed.coords_enc[NONCE:], context
        )
        point = json.loads(plain)
        return float(point["lat"]), float(point["lng"])
