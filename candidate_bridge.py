"""Bind a local package to a reviewed GitHub run, without granting trust.

Inspection of a downloaded artifact is not an independent attestation. This
module deliberately produces a *blocked* candidate until a separate verifier
has been implemented. Does not sign, fetch secrets, dispatch, or publish.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path
from github_sync import REPOSITORIES

SHA = re.compile(r"[0-9a-f]{40}\Z")


class CandidateBridgeError(ValueError):
    pass


def bind_candidate(app, artifact, review, *, expected_artifact_sha256):
    if app not in REPOSITORIES or not isinstance(review, dict):
        raise CandidateBridgeError('Uygulama veya inceleme bilgisi geçersiz')
    if review.get('app') != app or review.get('repository') != REPOSITORIES[app]:
        raise CandidateBridgeError('İnceleme farklı depoya ait')
    commit, run_id = review.get('commit'), review.get('run_id')
    if not isinstance(commit, str) or not SHA.fullmatch(commit) or type(run_id) is not int or run_id <= 0:
        raise CandidateBridgeError('GitHub commit veya işlem kimliği geçersiz')
    if review.get('artifact_inspected') is not True or review.get('github_job_success_observed') is not True:
        raise CandidateBridgeError('GitHub incelemesi tamamlanmadı')
    if review.get('independent_attestation_verified') is not False or review.get('signing_allowed') is not False:
        raise CandidateBridgeError('İnceleme kanıtı beklenmeyen izin içeriyor')
    if not isinstance(expected_artifact_sha256, str) or not re.fullmatch('[a-f0-9]{64}', expected_artifact_sha256):
        raise CandidateBridgeError('Beklenen paket özeti geçersiz')
    path = Path(artifact)
    if path.is_symlink() or not path.is_file() or path.suffix.lower() not in {'.exe', '.zip'}:
        raise CandidateBridgeError('İmzalama adayı geçersiz')
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for part in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(part)
    if digest.hexdigest() != expected_artifact_sha256:
        raise CandidateBridgeError('Paket SHA-256 eşleşmiyor')
    return {
        'app': app, 'repository': REPOSITORIES[app], 'commit': commit, 'run_id': run_id,
        'filename': path.name, 'sha256': digest.hexdigest(),
        'candidate_validated': False, 'independent_attestation_verified': False,
        'signing_allowed': False, 'release_eligible': False, 'published': False,
        'reason': 'GitHub iş kanıtı bağımsız test/runner izolasyon kanıtı değildir',
    }
