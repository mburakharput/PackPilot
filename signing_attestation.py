"""Verify a separately signed build attestation before considering isolated signing.

The verifier key must be provisioned independently of the GitHub runner and
artifacts. This module NEVER signs a package or grants publication authority.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from github_sync import REPOSITORIES

DOMAIN = b'PAKETLEME-MERKEZI-BUILD-ATTESTATION-V1\x00'
HEX40 = re.compile(r'[0-9a-f]{40}\Z')
HEX64 = re.compile(r'[0-9a-f]{64}\Z')
FIELDS = frozenset({'schema', 'app', 'repository', 'commit', 'run_id', 'artifact_sha256',
                    'tests_passed', 'runner_isolated', 'builder_identity'})
REPORT_FIELDS = FIELDS | {'report_sha256', 'test_count'}


class AttestationError(ValueError):
    pass


def canonical_payload(claims: dict) -> bytes:
    if not isinstance(claims, dict) or set(claims) not in (FIELDS, REPORT_FIELDS):
        raise AttestationError('Kanıt alanları eksik veya beklenmeyen alan var')
    return DOMAIN + json.dumps(claims, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                               allow_nan=False).encode('utf-8')


def verify_attestation(*, app: str, artifact: str | Path, claims: dict,
                       signature: bytes, trusted_verifier_pem: bytes,
                       expected_commit: str, expected_run_id: int,
                       expected_builder_identity: str) -> dict:
    """Verify detached evidence against an independently provisioned verifier key.

    The attestor must be isolated from untrusted build code. A valid signature
    alone cannot prove its operator actually verified tests or runner isolation.
    """
    if app not in REPOSITORIES or not isinstance(expected_builder_identity, str) or not expected_builder_identity:
        raise AttestationError('Uygulama veya güvenilir doğrulayıcı kimliği geçersiz')
    if not isinstance(expected_commit, str) or not HEX40.fullmatch(expected_commit):
        raise AttestationError('Beklenen commit geçersiz')
    if type(expected_run_id) is not int or expected_run_id <= 0:
        raise AttestationError('Beklenen işlem kimliği geçersiz')
    payload = canonical_payload(claims)
    if (claims['schema'] not in (1, 2) or
            (claims['schema'] == 1 and set(claims) != FIELDS) or
            (claims['schema'] == 2 and (set(claims) != REPORT_FIELDS or
              not isinstance(claims['report_sha256'], str) or
              not HEX64.fullmatch(claims['report_sha256']) or
              type(claims['test_count']) is not int or claims['test_count'] < 1)) or
            claims['app'] != app or
            claims['repository'] != REPOSITORIES[app] or
            claims['commit'] != expected_commit or claims['run_id'] != expected_run_id or
            claims['builder_identity'] != expected_builder_identity or
            claims['tests_passed'] is not True or claims['runner_isolated'] is not True or
            not isinstance(claims['artifact_sha256'], str) or
            not HEX64.fullmatch(claims['artifact_sha256'])):
        raise AttestationError('Derleme kanıtının kimliği veya güvenlik koşulları eşleşmiyor')
    if not isinstance(signature, bytes) or len(signature) != 64:
        raise AttestationError('Kanıt imzası geçersiz')
    try:
        verifier = serialization.load_pem_public_key(trusted_verifier_pem)
        if not isinstance(verifier, Ed25519PublicKey):
            raise AttestationError('Bağımsız doğrulayıcı anahtarı Ed25519 değil')
        verifier.verify(signature, payload)
    except (ValueError, TypeError, InvalidSignature) as exc:
        raise AttestationError('Bağımsız kanıt imzası doğrulanamadı') from exc
    path = Path(artifact)
    if not path.is_file() or path.is_symlink() or path.suffix.lower() not in ('.zip', '.exe'):
        raise AttestationError('İmzalanacak dosya geçersiz')
    h = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            h.update(chunk)
    if h.hexdigest() != claims['artifact_sha256']:
        raise AttestationError('Kanıt paketin SHA-256 değeriyle uyuşmuyor')
    return {'app': app, 'commit': expected_commit, 'run_id': expected_run_id,
            'sha256': h.hexdigest(), 'attestation_signature_verified': True,
            'signing_allowed': False, 'release_eligible': False, 'published': False,
            'reason': 'Güvenilir kanıt üreticisinin ve anahtar yalıtımının gerçek kurulumu ayrıca doğrulanmalı'}
