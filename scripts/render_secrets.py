#!/usr/bin/env python3
"""Generate the secrets TerraTrix needs on Render: `python scripts/render_secrets.py`.

Prints values to paste into the Render dashboard (service tt-api, Environment). Nothing is
written to disk and nothing is sent anywhere. Run it once per environment and keep the output
in your password manager: lose TT_COORDS_KEYS and the stored exact coordinates become unreadable.

  --rotate-coords "v1:<hex>"   print a ring that adds a new key after the existing one
"""

from __future__ import annotations

import argparse
import base64
import os

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa


def jwt_private_key() -> str:
    """The signing key as ONE line of base64 (PKCS#8 DER): no line breaks for a dashboard to lose.

    The API also accepts the usual multi-line PEM block; this form is just harder to paste wrong.
    """
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    der = key.private_bytes(
        serialization.Encoding.DER,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    return base64.b64encode(der).decode()


def next_ring(existing: str | None) -> str:
    if not existing:
        return f"v1:{os.urandom(32).hex()}"
    ids = [entry.split(":", 1)[0] for entry in existing.split(",") if entry.strip()]
    numbers = [int(i[1:]) for i in ids if i[1:].isdigit()]
    return f"{existing},v{max(numbers, default=len(ids)) + 1}:{os.urandom(32).hex()}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--rotate-coords", metavar="CURRENT_RING")
    args = parser.parse_args()

    if args.rotate_coords:
        print("TT_COORDS_KEYS (new key added last; keep the old ones, they open old reports):")
        print(next_ring(args.rotate_coords))
        return
    print("# TT_JWT_PRIVATE_KEY (one line; paste all of it)")
    print(jwt_private_key())
    print("# TT_COORDS_KEYS (the encryption keys for exact farm coordinates; back this up)")
    print(next_ring(None))


if __name__ == "__main__":
    main()
