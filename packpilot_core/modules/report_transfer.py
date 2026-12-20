"""Untrusted, portable report handoff between build and independent review.

A transfer manifest is NOT an attestation and MUST NOT supply the trusted digest
used by report_attestation_pipeline.review_and_attest.  The receiving verifier
must obtain its expected SHA-256 through an independent authenticated channel.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from github_sync import REPOSITORIES
from test_report_review import MAX_REPORT_SIZE, review_junit_report

HEX40 = re.compile(r'[0-9a-f]{40}\Z')
HEX64 = re.compile(r'[0-9a-f]{64}\Z')
MAX_MANIFEST_SIZE = 16 * 1024


class ReportTransferError(ValueError):
    pass


def _digest(path: Path, limit: int) -> str:
    if not path.is_file() or path.is_symlink():
        raise ReportTransferError('Normal dosya gerekli')
    with path.open('rb') as handle:
        data = handle.read(limit + 1)
    if len(data) > limit:
        raise ReportTransferError('Dosya boyutu sınırı aşıldı')
    return hashlib.sha256(data).hexdigest()


def _identity(app: str, commit: str, run_id: int) -> None:
    if (app not in REPOSITORIES or not isinstance(commit, str)
            or HEX40.fullmatch(commit) is None or type(run_id) is not int
            or run_id < 1):
        raise ReportTransferError('Derleme kimliği geçersiz')


def prepare_transfer(*, app: str, commit: str, run_id: int,
                     report_path: str | Path, artifact_path: str | Path) -> dict:
    """Produce an in-memory *untrusted* manifest; do not copy or execute files."""
    _identity(app, commit, run_id)
    report, artifact = Path(report_path), Path(artifact_path)
    if (report.suffix.lower() != '.xml' or artifact.suffix.lower() not in {'.zip', '.exe'}
            or report.resolve() == artifact.resolve()):
        raise ReportTransferError('Dosya türü geçersiz')
    report_digest = _digest(report, MAX_REPORT_SIZE)
    artifact_digest = _digest(artifact, 2 * 1024 * 1024 * 1024)
    return {'schema': 1, 'app': app, 'repository': REPOSITORIES[app],
            'commit': commit, 'run_id': run_id,
            'report_sha256': report_digest, 'artifact_sha256': artifact_digest,
            'report_name': report.name, 'artifact_name': artifact.name,
            'untrusted_transfer': True, 'source_authenticity_verified': False,
            'runner_isolation_proven': False, 'signing_allowed': False,
            'release_eligible': False, 'published': False}


def receive_transfer(*, manifest_path: str | Path, report_path: str | Path,
                     artifact_path: str | Path, trusted_report_sha256: str,
                     trusted_artifact_sha256: str, min_tests: int = 1) -> dict:
    """Review transferred files against two independently obtained digests.

    Values inside the manifest can ONLY be checked for agreement, never used as
    authoritative expected digests. This function grants no signing privileges.
    """
    manifest_path = Path(manifest_path)
    _digest(manifest_path, MAX_MANIFEST_SIZE)
    try:
        manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    except (UnicodeError, ValueError, OSError) as exc:
        raise ReportTransferError('Aktarım kaydı okunamadı') from exc
    if not isinstance(manifest, dict) or manifest.get('schema') != 1:
        raise ReportTransferError('Aktarım şeması geçersiz')
    app, commit, run_id = (manifest.get(k) for k in ('app', 'commit', 'run_id'))
    _identity(app, commit, run_id)
    if (not isinstance(trusted_report_sha256, str)
            or not HEX64.fullmatch(trusted_report_sha256)
            or not isinstance(trusted_artifact_sha256, str)
            or not HEX64.fullmatch(trusted_artifact_sha256)):
        raise ReportTransferError('Bağımsız özetler gerekli')
    report, artifact = Path(report_path), Path(artifact_path)
    if (manifest.get('repository') != REPOSITORIES[app]
            or manifest.get('report_name') != report.name
            or manifest.get('artifact_name') != artifact.name
            or report.suffix.lower() != '.xml'
            or artifact.suffix.lower() not in {'.zip', '.exe'}
            or report.resolve() == artifact.resolve()
            or manifest.get('report_sha256') != trusted_report_sha256
            or manifest.get('artifact_sha256') != trusted_artifact_sha256):
        raise ReportTransferError('Aktarım kayıtları uyuşmuyor')
    # Fail closed on attempts to smuggle approval into runner-origin metadata.
    for claim in ('signing_allowed', 'release_eligible', 'published',
                  'source_authenticity_verified', 'runner_isolation_proven'):
        if manifest.get(claim) is not False:
            raise ReportTransferError('Yetkisiz güven iddiası')
    if manifest.get('untrusted_transfer') is not True:
        raise ReportTransferError('Güven sınırı belirtilmemiş')
    if _digest(artifact, 2 * 1024 * 1024 * 1024) != trusted_artifact_sha256:
        raise ReportTransferError('Artifact özeti uyuşmuyor')
    result = review_junit_report(app=app, commit=commit, run_id=run_id,
                                 report_path=report, expected_sha256=trusted_report_sha256,
                                 min_tests=min_tests)
    return {'app': app, 'repository': REPOSITORIES[app], 'commit': commit,
            'run_id': run_id, 'report_sha256': trusted_report_sha256,
            'artifact_sha256': trusted_artifact_sha256,
            'tests_passed': result['tests_passed'], 'integrity_verified': True,
            'source_authenticity_verified': False, 'runner_isolation_proven': False,
            'signing_allowed': False, 'release_eligible': False, 'published': False}
