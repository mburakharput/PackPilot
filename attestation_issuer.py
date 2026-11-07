"""Offline, operator-gated attestation issuer.

Run ONLY on a separately controlled signing workstation. Never install this
module with an attestation private key on an untrusted build runner.
A signature records the operator's review; it cannot prove isolation itself.
"""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from github_sync import REPOSITORIES
from signing_attestation import canonical_payload, AttestationError

HEX40 = re.compile(r'[0-9a-f]{40}\Z')


def issue_attestation(*, app: str, artifact: str | Path, commit: str,
                      run_id: int, builder_identity: str, key_path: str | Path,
                      reviewed_test_report: bool = False,
                      reviewed_runner_isolation: bool = False,
                      operator_approved: bool = False,
                      running_on_build_runner: bool = True,
                      reviewed_report: dict | None = None) -> dict:
    """Return signed bytes in memory; caller controls storage and distribution.

    Explicit fail-closed default: callers must establish they are not executing
    in the build-runner trust domain and confirm both independent reviews.
    This function cannot itself establish host isolation or report authenticity.
    """
    if (not operator_approved or not reviewed_test_report or
            not reviewed_runner_isolation or running_on_build_runner):
        raise AttestationError('Bağımsız inceleme, operatör onayı ve runner ayrımı gerekli')
    if app not in REPOSITORIES or not isinstance(commit, str) or not HEX40.fullmatch(commit):
        raise AttestationError('Uygulama veya commit geçersiz')
    if type(run_id) is not int or run_id <= 0:
        raise AttestationError('İşlem kimliği geçersiz')
    if (not isinstance(builder_identity, str) or not builder_identity.strip() or
            len(builder_identity) > 128):
        raise AttestationError('Doğrulayıcı kimliği geçersiz')
    artifact = Path(artifact)
    key_path = Path(key_path)
    if (not artifact.is_file() or artifact.is_symlink() or
            artifact.suffix.lower() not in {'.exe', '.zip'}):
        raise AttestationError('Artifact dosyası geçersiz')
    if (not key_path.is_file() or key_path.is_symlink() or
            key_path.resolve() == artifact.resolve()):
        raise AttestationError('Kanıt üreticisi anahtar dosyası geçersiz')
    # Deliberately no logging of PEM or private-key bytes.
    try:
        private_key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    except (ValueError, TypeError, OSError) as exc:
        raise AttestationError('Bağımsız doğrulayıcı anahtarı okunamadı') from exc
    if not isinstance(private_key, Ed25519PrivateKey):
        raise AttestationError('Kanıt üreticisi anahtarı Ed25519 değil')
    h = hashlib.sha256()
    with artifact.open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            h.update(block)
    claims = {'schema': 1, 'app': app, 'repository': REPOSITORIES[app],
              'commit': commit, 'run_id': run_id, 'artifact_sha256': h.hexdigest(),
              'tests_passed': True, 'runner_isolated': True,
              'builder_identity': builder_identity}
    if reviewed_report is not None:
        if (not isinstance(reviewed_report, dict) or
                reviewed_report.get('app') != app or
                reviewed_report.get('repository') != REPOSITORIES[app] or
                reviewed_report.get('commit') != commit or
                reviewed_report.get('run_id') != run_id or
                reviewed_report.get('integrity_verified') is not True or
                reviewed_report.get('source_authenticity_verified') is not False or
                type(reviewed_report.get('tests_passed')) is not int or
                reviewed_report['tests_passed'] < 1 or
                not isinstance(reviewed_report.get('report_sha256'), str) or
                not re.fullmatch(r'[0-9a-f]{64}', reviewed_report['report_sha256'])):
            raise AttestationError('İncelenen rapor derlemeyle eşleşmiyor')
        claims.update(schema=2, report_sha256=reviewed_report['report_sha256'],
                      test_count=reviewed_report['tests_passed'])
    signature = private_key.sign(canonical_payload(claims))
    return {'claims': claims, 'signature': signature,
            'signing_allowed': False, 'release_eligible': False, 'published': False,
            'review_required': True}
