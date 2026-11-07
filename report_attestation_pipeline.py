"""Offline report-to-attestation review, with no automatic trust escalation.

This workflow must run on a separately administered workstation. The expected
JUnit digest must be obtained through a genuinely independent trusted channel.
Neither GitHub artifacts nor a runner-provided checksum establish that trust.
"""
from __future__ import annotations

from pathlib import Path

from attestation_issuer import issue_attestation
from signing_attestation import AttestationError, verify_attestation
from test_report_review import review_junit_report


def review_and_attest(*, app: str, artifact: str | Path, commit: str,
                      run_id: int, report_path: str | Path, expected_report_sha256: str,
                      builder_identity: str, key_path: str | Path,
                      trusted_verifier_pem: bytes,
                      independent_report_origin_confirmed: bool = False,
                      reviewed_runner_isolation: bool = False,
                      operator_approved: bool = False,
                      running_on_build_runner: bool = True,
                      min_tests: int = 1) -> dict:
    """Issue and self-verify an attestation after explicit offline review.

    Boolean confirmations are operator declarations, not technical proof of
    the host isolation or test provenance. Nothing here grants signing rights.
    """
    if (not independent_report_origin_confirmed or not reviewed_runner_isolation
            or not operator_approved or running_on_build_runner):
        raise AttestationError('Bağımsız rapor kökeni, izolasyon ve operatör onayı gerekli')
    report = review_junit_report(app=app, commit=commit, run_id=run_id,
                                 report_path=report_path,
                                 expected_sha256=expected_report_sha256,
                                 min_tests=min_tests)
    issued = issue_attestation(app=app, artifact=artifact, commit=commit, run_id=run_id,
                               builder_identity=builder_identity, key_path=key_path,
                               reviewed_test_report=True,
                               reviewed_runner_isolation=reviewed_runner_isolation,
                               operator_approved=operator_approved,
                               running_on_build_runner=running_on_build_runner,
                               reviewed_report=report)
    verified = verify_attestation(app=app, artifact=artifact, claims=issued['claims'],
                                  signature=issued['signature'],
                                  trusted_verifier_pem=trusted_verifier_pem,
                                  expected_commit=commit, expected_run_id=run_id,
                                  expected_builder_identity=builder_identity)
    return {'app': app, 'commit': commit, 'run_id': run_id,
            'report_sha256': report['report_sha256'],
            'tests_passed': report['tests_passed'],
            'artifact_sha256': verified['sha256'],
            'attestation_signature_verified': True,
            'source_authenticity_verified': False,
            'runner_isolation_proven': False,
            'signing_allowed': False, 'release_eligible': False, 'published': False,
            'attestation': {'claims': issued['claims'], 'signature': issued['signature']}}
