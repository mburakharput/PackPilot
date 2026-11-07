"""Bind an independently signed schema-2 attestation to a quarantined handoff.

This operation does not establish the attestor's machine isolation, authorize
signing, extract executable payloads, dispatch Actions, or publish anything.
"""
from __future__ import annotations

from pathlib import Path

from signing_attestation import AttestationError, verify_attestation
from transfer_inbox import inspect_inbox, TransferInboxError
from test_report_review import TestReportError
from report_transfer import ReportTransferError


class QuarantineAttestationError(ValueError):
    pass


def review_quarantined_attestation(*, quarantine_folder: str | Path, app: str,
                                  commit: str, run_id: int,
                                  trusted_report_sha256: str,
                                  trusted_artifact_sha256: str,
                                  claims: dict, signature: bytes,
                                  trusted_verifier_pem: bytes,
                                  expected_builder_identity: str,
                                  min_tests: int = 1) -> dict:
    """Verify copied bytes, signed claims, report digest and passed-test count.

    All expected identity/digest/key inputs must be obtained independently of
    the handoff directory. The attestation key must be provisioned out of band.
    """
    folder = Path(quarantine_folder)
    try:
        inspected = inspect_inbox(folder=folder, app=app, commit=commit,
                                  run_id=run_id,
                                  trusted_report_sha256=trusted_report_sha256,
                                  trusted_artifact_sha256=trusted_artifact_sha256,
                                  min_tests=min_tests)
        artifacts = [p for p in folder.iterdir() if p.suffix.lower() in ('.zip', '.exe')]
        if len(artifacts) != 1:
            raise QuarantineAttestationError('Tek paket gerekli')
        # Legacy schema-1 contains no report digest. It must not pass this gate.
        if not isinstance(claims, dict) or claims.get('schema') != 2:
            raise QuarantineAttestationError('Rapor özeti imzalı şema 2 gerekli')
        if (claims.get('report_sha256') != inspected['report_sha256'] or
                type(claims.get('test_count')) is not int or
                claims['test_count'] != inspected['tests_passed'] or
                claims.get('artifact_sha256') != inspected['artifact_sha256']):
            raise QuarantineAttestationError('İmzalı rapor/paket kanıtları uyuşmuyor')
        verified = verify_attestation(app=app, artifact=artifacts[0], claims=claims,
                                      signature=signature,
                                      trusted_verifier_pem=trusted_verifier_pem,
                                      expected_commit=commit, expected_run_id=run_id,
                                      expected_builder_identity=expected_builder_identity)
        if verified['sha256'] != inspected['artifact_sha256']:
            raise QuarantineAttestationError('İmzalı paket özeti uyuşmuyor')
    except (TransferInboxError, ReportTransferError, TestReportError, AttestationError, OSError) as exc:
        raise QuarantineAttestationError('Karantina ve imzalı kanıt doğrulanamadı') from exc
    return {'app': app, 'repository': inspected['repository'], 'commit': commit,
            'run_id': run_id, 'report_sha256': inspected['report_sha256'],
            'artifact_sha256': inspected['artifact_sha256'],
            'tests_passed': inspected['tests_passed'],
            'quarantine_inspected': True, 'signed_report_bound': True,
            'attestation_signature_verified': True,
            'trusted_transport_verified': False,
            'runner_isolation_proven': False, 'signing_allowed': False,
            'release_eligible': False, 'published': False}
