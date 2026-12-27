import hashlib

import pytest

pytestmark = pytest.mark.usefixtures("registered_test_apps")
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from github_sync import REPOSITORIES
from report_attestation_pipeline import review_and_attest
from signing_attestation import AttestationError
from test_report_review import TestReportError

XML = b'<testsuite tests="1" failures="0" errors="0" skipped="0"><testcase name="good"/></testsuite>'


def fixture(tmp_path):
    app = next(iter(REPOSITORIES))
    artifact = tmp_path / 'app.zip'
    artifact.write_bytes(b'candidate')
    report = tmp_path / 'report.xml'
    report.write_bytes(XML)
    key = Ed25519PrivateKey.generate()
    private = tmp_path / 'private.pem'
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                           serialization.PrivateFormat.PKCS8,
                                           serialization.NoEncryption()))
    public = key.public_key().public_bytes(serialization.Encoding.PEM,
                                           serialization.PublicFormat.SubjectPublicKeyInfo)
    return dict(app=app, artifact=artifact, commit='a' * 40, run_id=14,
                report_path=report, expected_report_sha256=hashlib.sha256(XML).hexdigest(),
                builder_identity='isolated-verifier', key_path=private,
                trusted_verifier_pem=public,
                independent_report_origin_confirmed=True,
                reviewed_runner_isolation=True, operator_approved=True,
                running_on_build_runner=False)


def test_offline_review_and_attest_does_not_authorize_signing(tmp_path):
    result = review_and_attest(**fixture(tmp_path))
    assert result['tests_passed'] == 1
    assert result['attestation_signature_verified']
    assert result['attestation']['claims']['schema'] == 2
    assert result['attestation']['claims']['report_sha256'] == result['report_sha256']
    assert result['attestation']['claims']['test_count'] == 1
    assert not result['signing_allowed']
    assert not result['source_authenticity_verified']


@pytest.mark.parametrize('change', [
    {'independent_report_origin_confirmed': False},
    {'reviewed_runner_isolation': False},
    {'operator_approved': False},
    {'running_on_build_runner': True},
])
def test_requires_independent_operator_review(tmp_path, change):
    args = fixture(tmp_path)
    args.update(change)
    with pytest.raises(AttestationError):
        review_and_attest(**args)


def test_report_tampering_fails_before_issuing(tmp_path):
    args = fixture(tmp_path)
    args['report_path'].write_bytes(XML + b' ')
    with pytest.raises(TestReportError):
        review_and_attest(**args)


def test_wrong_independent_public_key_fails(tmp_path):
    args = fixture(tmp_path)
    other = Ed25519PrivateKey.generate()
    args['trusted_verifier_pem'] = other.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    with pytest.raises(AttestationError):
        review_and_attest(**args)


def test_failed_junit_test_fails(tmp_path):
    args = fixture(tmp_path)
    broken = b'<testsuite tests="1" failures="1" errors="0" skipped="0"><testcase><failure/></testcase></testsuite>'
    args['report_path'].write_bytes(broken)
    args['expected_report_sha256'] = hashlib.sha256(broken).hexdigest()
    with pytest.raises(TestReportError):
        review_and_attest(**args)


def test_report_digest_change_invalidates_signed_claims(tmp_path):
    from signing_attestation import verify_attestation
    args = fixture(tmp_path)
    result = review_and_attest(**args)
    claims = dict(result['attestation']['claims'])
    claims['report_sha256'] = '0' * 64
    with pytest.raises(AttestationError):
        verify_attestation(app=args['app'], artifact=args['artifact'],
                           claims=claims, signature=result['attestation']['signature'],
                           trusted_verifier_pem=args['trusted_verifier_pem'],
                           expected_commit=args['commit'], expected_run_id=args['run_id'],
                           expected_builder_identity=args['builder_identity'])
