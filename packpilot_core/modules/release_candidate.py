"""Offline, fail-closed release candidate gate; no signing, network or publishing."""
from __future__ import annotations
import hashlib
import json
import re
from pathlib import Path
from github_sync import REPOSITORIES

HEX40 = re.compile(r'[0-9a-f]{40}', re.I)
HEX64 = re.compile(r'[0-9a-f]{64}', re.I)


def prepare_release_candidate(app: str, artifact_path: str | Path, *, commit: str,
                              run_id: int, independent_sha256: str,
                              attestation: dict, signature_key_fingerprint: str) -> dict:
    """Prepare a reviewable plan, never an authorization to publish or sign.

    The attestation must be independently sourced from the approved workflow's
    verified build record. Callers cannot replace this with artifact metadata.
    """
    if app not in REPOSITORIES or not isinstance(commit, str) or not HEX40.fullmatch(commit):
        raise ValueError('Uygulama veya Git commit geçersiz')
    if type(run_id) is not int or run_id <= 0:
        raise ValueError('Derleme işlem kimliği geçersiz')
    if not isinstance(independent_sha256, str) or not HEX64.fullmatch(independent_sha256):
        raise ValueError('Bağımsız SHA-256 gerekli')
    if not isinstance(signature_key_fingerprint, str) or not HEX64.fullmatch(signature_key_fingerprint):
        raise ValueError('Uygulama imza anahtarının parmak izi gerekli')
    if not isinstance(attestation, dict) or not all(attestation.get(k) is True for k in
            ('tests_passed', 'approved_workflow', 'trusted_commit', 'runner_isolated', 'smoke_passed')):
        raise ValueError('Yayın öncesi güvenilir test ve izolasyon kanıtı eksik')
    if (attestation.get('app') != app or attestation.get('repository') != REPOSITORIES[app] or
        str(attestation.get('commit', '')).lower() != commit.lower() or
        attestation.get('run_id') != run_id):
        raise ValueError('Doğrulama kanıtı uygulama veya derlemeyle eşleşmiyor')
    path = Path(artifact_path)
    if not path.is_file() or path.is_symlink() or path.suffix.lower() not in {'.exe', '.zip'}:
        raise ValueError('Beklenen EXE/ZIP paketi bulunamadı')
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    if h.hexdigest() != independent_sha256.lower():
        raise ValueError('Bağımsız paket SHA-256 uyuşmuyor')
    return {'app': app, 'repository': REPOSITORIES[app], 'commit': commit.lower(),
            'run_id': run_id, 'filename': path.name, 'sha256': h.hexdigest(),
            'key_fingerprint': signature_key_fingerprint.lower(),
            'candidate_validated': True, 'signing_allowed_automatically': False,
            'signed': False, 'release_eligible': False, 'published': False,
            'manual_review_required': True}
