"""Explicit, local Ed25519 signing of a previously reviewed candidate.

Never dispatches workflows, changes update trust stores, or publishes releases.
A candidate dictionary alone is not a trusted attestation; this function only
checks consistency and produces a LOCAL signature with independent verification.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from github_sync import REPOSITORIES
from signing_manager import SigningError, key_status, sign_artifact
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from signature_verify import verify_release_artifact

_SHA256 = re.compile(r"[a-f0-9]{64}\Z", re.I)


def sign_reviewed_candidate(config_path, app, artifact, candidate, trusted_public_key,
                            *, operator_approved=False):
    if operator_approved is not True:
        raise SigningError('İmzalama için açık kullanıcı onayı gerekli')
    if app not in REPOSITORIES or not isinstance(candidate, dict):
        raise SigningError('Uygulama veya aday bilgisi geçersiz')
    if (candidate.get('app') != app or candidate.get('repository') != REPOSITORIES[app]
            or candidate.get('candidate_validated') is not True
            or candidate.get('published') is not False):
        raise SigningError('Aday paketin kimliği veya durumu uyuşmuyor')
    record = key_status(config_path, app)
    if record is None:
        raise SigningError('Uygulamanın anahtarı kayıtlı değil')
    expected_fingerprint = candidate.get('key_fingerprint')
    if not isinstance(expected_fingerprint, str) or expected_fingerprint != record['fingerprint']:
        raise SigningError('Uygulamaya özel anahtar parmak izi eşleşmiyor')
    # Check the independently trusted verification key BEFORE writing any
    # signature sidecars. A wrong PEM must not produce a signed-looking file.
    try:
        trusted_path = Path(trusted_public_key)
        trusted = serialization.load_pem_public_key(trusted_path.read_bytes())
        if not isinstance(trusted, Ed25519PublicKey):
            raise SigningError('Güvenilir açık anahtar Ed25519 değil')
        trusted_raw = trusted.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    except (OSError, ValueError, TypeError) as exc:
        raise SigningError('Güvenilir açık anahtar okunamadı') from exc
    if hashlib.sha256(trusted_raw).hexdigest() != record['fingerprint']:
        raise SigningError('Bağımsız açık anahtar kayıtlı anahtarla eşleşmiyor')
    expected_digest = candidate.get('sha256')
    if not isinstance(expected_digest, str) or not _SHA256.fullmatch(expected_digest):
        raise SigningError('Aday SHA-256 geçersiz')
    path = Path(artifact)
    if (not path.is_file() or path.is_symlink() or path.name != candidate.get('filename')
            or path.suffix.lower() not in {'.zip', '.exe'}):
        raise SigningError('Aday dosya adı veya türü uyuşmuyor')
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    if h.hexdigest() != expected_digest.lower():
        raise SigningError('Aday paket imzalama öncesinde değişmiş')
    # The trusted public key is provided separately, not extracted from artifact.
    result = sign_artifact(config_path, app, path)
    verified = verify_release_artifact(path, result['signature'], trusted_public_key, expected_digest)
    return {
        'app': app, 'commit': candidate.get('commit'), 'run_id': candidate.get('run_id'),
        'sha256': expected_digest.lower(), 'signature': result['signature'],
        'fingerprint': record['fingerprint'], 'signature_verified': verified['verified'],
        'status': 'LOCAL_SIGNED_REVIEW_REQUIRED', 'draft_created': False,
        'release_eligible': False, 'published': False,
    }
