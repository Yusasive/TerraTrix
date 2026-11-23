"""Envelope encryption of exact coordinates (ARCHITECTURE §18.1 to §18.3).

Each report's coordinates are encrypted with a fresh 256-bit data key (AES-256-GCM).
The data key is wrapped by a key provider and stored next to the ciphertext. The
encryption context {org_id, report_id, purpose} is bound as associated data, so a
ciphertext cannot be moved to another report or organization.

Key providers: a static local master key (development and tests only) and a versioned key
ring from a secret environment variable (deployed). A deployed environment refuses to start
without a ring rather than store weakly protected data.

The key ring wraps each report's data key with AES-256-GCM under the newest key and records
which key did it inside the wrapped value, so keys can be rotated: add a new key at the end of
the ring and every new report uses it, while old reports still open with the key that wrapped
them. The ring lives in the platform's secret store, so anyone who can read the service's
environment can read it: exact coordinates are therefore also purged after the retention period.
"""

from __future__ import annotations

import json
import os
import re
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


KEY_ID_MAX = 32


def parse_key_ring(spec: str) -> list[tuple[str, bytes]]:
    """`v1:<64 hex>,v2:<64 hex>` -> [(id, key)]. The last entry is the active key."""
    ring: list[tuple[str, bytes]] = []
    entries = [e.strip() for e in spec.split(",") if e.strip()]
    # A lone key without its id (64 hex characters, "v1:" left off when pasting) is the first key.
    if len(entries) == 1 and ":" not in entries[0] and re.fullmatch(r"[0-9a-fA-F]{64}", entries[0]):
        entries = [f"v1:{entries[0]}"]
    for entry in entries:
        key_id, _, hex_key = entry.partition(":")
        if not key_id or not hex_key or len(key_id.encode()) > KEY_ID_MAX:
            # Describe the value without showing it.
            raise ValueError(
                "key ring entries look like v1:<64 hex characters>; got "
                f"{len(entry)} characters {'with' if ':' in entry else 'without'} a ':'"
            )
        try:
            key = bytes.fromhex(hex_key)
        except ValueError as exc:
            raise ValueError(f"key {key_id!r} is not hexadecimal") from exc
        if len(key) != 32:
            raise ValueError(f"key {key_id!r} must be 32 bytes (64 hex characters)")
        if key == bytes(32):
            raise ValueError(f"key {key_id!r} is all zeros: generate a random key")
        if any(key_id == known for known, _ in ring):
            raise ValueError(f"key id {key_id!r} appears twice")
        ring.append((key_id, key))
    if not ring:
        raise ValueError("the key ring is empty")
    return ring


@dataclass(frozen=True)
class KeyRingProvider:
    """Wraps data keys under the newest ring key; unwraps with whichever key wrapped them.

    The wrapped value is `len(id) | id | nonce | ciphertext`, so it names its own key.
    """

    ring: tuple[tuple[str, bytes], ...]

    @classmethod
    def from_spec(cls, spec: str) -> KeyRingProvider:
        # Pasted values often carry quotes or surrounding whitespace.
        return cls(tuple(parse_key_ring(spec.strip().strip("\"'"))))

    @property
    def key_ref(self) -> str:
        return f"ring:{self.ring[-1][0]}"

    def wrap(self, data_key: bytes, context: bytes) -> bytes:
        key_id, key = self.ring[-1]
        nonce = os.urandom(NONCE)
        name = key_id.encode()
        return bytes([len(name)]) + name + nonce + AESGCM(key).encrypt(nonce, data_key, context)

    def unwrap(self, wrapped: bytes, context: bytes) -> bytes:
        length = wrapped[0]
        name = wrapped[1 : 1 + length].decode()
        keys = dict(self.ring)
        if name not in keys:
            raise KeyError(f"coordinates were wrapped with key {name!r}, which is not in the ring")
        body = wrapped[1 + length :]
        return AESGCM(keys[name]).decrypt(body[:NONCE], body[NONCE:], context)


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
