import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from github_sync import REPOSITORIES
from signing_attestation import verify_attestation, AttestationError
from attestation_issuer import issue_attestation


def setup(tmp_path, monkeypatch):
    # An empty user registry is valid. A temporary in-memory registration
    # isolates attestation tests without weakening production allowlists.
    app = "test-attestation-app"
    monkeypatch.setitem(REPOSITORIES, app, "test-owner/test-repository")
    artifact = tmp_path / 'candidate.zip'
    artifact.write_bytes(b'package')
    key = Ed25519PrivateKey.generate()
    private = tmp_path / 'attestor.pem'
    private.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                                          serialization.PrivateFormat.PKCS8,
                                          serialization.NoEncryption()))
    public = key.public_key().public_bytes(serialization.Encoding.PEM,
                                           serialization.PublicFormat.SubjectPublicKeyInfo)
    kwargs = dict(app=app, artifact=artifact, commit='b'*40, run_id=55,
                  builder_identity='offline-reviewer', key_path=private,
                  operator_approved=True, reviewed_test_report=True,
                  reviewed_runner_isolation=True, running_on_build_runner=False)
    return kwargs, public


def test_offline_issued_attestation_roundtrip(tmp_path, monkeypatch):
    opts, pub = setup(tmp_path, monkeypatch)
    issued = issue_attestation(**opts)
    result = verify_attestation(app=opts['app'], artifact=opts['artifact'],
                                claims=issued['claims'], signature=issued['signature'],
                                trusted_verifier_pem=pub, expected_commit=opts['commit'],
                                expected_run_id=opts['run_id'],
                                expected_builder_identity=opts['builder_identity'])
    assert result['attestation_signature_verified']
    assert not issued['signing_allowed'] and not result['signing_allowed']


@pytest.mark.parametrize('override', [
    {'operator_approved': False}, {'reviewed_test_report': False},
    {'reviewed_runner_isolation': False}, {'running_on_build_runner': True},
    {'commit': 'INVALID'}, {'run_id': 0}, {'run_id': True},
])
def test_issuer_fails_closed(tmp_path, override, monkeypatch):
    opts, _ = setup(tmp_path, monkeypatch)
    opts.update(override)
    with pytest.raises(AttestationError):
        issue_attestation(**opts)


def test_key_is_not_artifact(tmp_path, monkeypatch):
    opts, _ = setup(tmp_path, monkeypatch)
    opts['key_path'] = opts['artifact']
    with pytest.raises(AttestationError):
        issue_attestation(**opts)


def test_modified_artifact_fails_verification(tmp_path, monkeypatch):
    opts, pub = setup(tmp_path, monkeypatch)
    issued = issue_attestation(**opts)
    opts['artifact'].write_bytes(b'tampered')
    with pytest.raises(AttestationError):
        verify_attestation(app=opts['app'], artifact=opts['artifact'],
                           claims=issued['claims'], signature=issued['signature'],
                           trusted_verifier_pem=pub, expected_commit=opts['commit'],
                           expected_run_id=opts['run_id'],
                           expected_builder_identity=opts['builder_identity'])
