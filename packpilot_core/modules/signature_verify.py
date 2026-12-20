"""Offline Ed25519 verification for exact release artifact bytes.

This module NEVER signs or uploads. The trusted public key must be supplied by
an administrator through an independently verified local PEM file; it must not
be fetched from the release being verified.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path


class VerificationError(ValueError):
    pass


def verify_release_artifact(
    artifact: str | Path,
    signature: str | Path,
    trusted_public_key_pem: str | Path,
    expected_sha256: str,
) -> dict[str, str | bool]:
    """Verify SHA-256, then the detached Ed25519 signature over raw artifact bytes.

    Raises VerificationError on mismatch; does not create a publish approval.
    Windows uses a locked raw message mapping; other hosts use a single snapshot.
    """
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError as exc:
        raise VerificationError("cryptography bağımlılığı gerekli") from exc

    if not re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha256):
        raise VerificationError("Geçersiz SHA-256 biçimi")
    try:
        sig = Path(signature).read_bytes()
        pem = Path(trusted_public_key_pem).read_bytes()
    except OSError as exc:
        raise VerificationError(f"Doğrulama dosyasına erişilemedi: {exc}") from exc
    if len(sig) != 64:
        raise VerificationError("Ed25519 imzası tam 64 bayt olmalı")
    try:
        key = serialization.load_pem_public_key(pem)
    except (ValueError, TypeError) as exc:
        raise VerificationError("Güvenilir PEM açık anahtarı okunamadı") from exc
    if not isinstance(key, Ed25519PublicKey):
        raise VerificationError("Açık anahtar Ed25519 türünde değil")
    try:
        from artifact_message import raw_message
        with raw_message(artifact) as payload:
            digest = hashlib.sha256(payload).hexdigest()
            if digest != expected_sha256.lower():
                raise VerificationError("SHA-256 uyuşmazlığı")
            key.verify(sig, payload)
    except OSError as exc:
        raise VerificationError(f"Doğrulama dosyasına erişilemedi: {exc}") from exc
    except InvalidSignature as exc:
        raise VerificationError("Ed25519 imzası geçersiz") from exc
    return {"verified": True, "sha256": digest, "algorithm": "Ed25519", "artifact": Path(artifact).name}
