#!/usr/bin/env python3
"""Rebuild the binary E06 teaching ZIP from its version-controlled base64 parts."""
from __future__ import annotations

import base64
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHUNKS = HERE / "package_chunks"
OUTPUT = HERE / "E06-teaching-assets.zip"
EXPECTED_SHA256 = "8eb867cb52a1d53497c9a8ca6467e26f0c29dfb4655d9d7fa3e06d59adfc00dc"
EXPECTED_BYTES = 6192649


def main() -> None:
    if OUTPUT.is_file():
        payload = OUTPUT.read_bytes()
        digest = hashlib.sha256(payload).hexdigest()
        if len(payload) == EXPECTED_BYTES and digest == EXPECTED_SHA256:
            print(f"Existing E06 teaching ZIP verified: {len(payload):,} bytes.")
            return

    parts = sorted(CHUNKS.glob("E06-teaching-assets.zip.b64.part*"))
    if not parts:
        raise SystemExit(f"No E06 package chunks found in {CHUNKS}")
    encoded = "".join(path.read_text(encoding="ascii").strip() for path in parts)
    try:
        payload = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise SystemExit(f"E06 teaching ZIP base64 reconstruction failed: {exc}") from exc

    digest = hashlib.sha256(payload).hexdigest()
    if len(payload) != EXPECTED_BYTES or digest != EXPECTED_SHA256:
        raise SystemExit(
            "E06 teaching ZIP integrity check failed: "
            f"bytes={len(payload)}, sha256={digest}"
        )
    OUTPUT.write_bytes(payload)
    print(f"Reconstructed {OUTPUT}: {len(payload):,} bytes; SHA256 verified.")


if __name__ == "__main__":
    main()
