import hashlib
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from candidate_signing import sign_reviewed_candidate
from github_sync import REPOSITORIES
from signing_manager import SigningError, enroll_key, fingerprint


def prepared(tmp_path):
    # Each caller opts into registered_test_apps; no fixed production catalog.
    app = 'mizansen'
    private = Ed25519PrivateKey.generate()
    key = tmp_path / 'my.key'
    key.write_bytes(private.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    public = tmp_path / 'trusted.pub.pem'
    public.write_bytes(private.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
    config = tmp_path / 'keys.json'
    enroll_key(config, app, key, fingerprint(private))
    artifact = tmp_path / 'build.zip'
    artifact.write_bytes(b'a validated candidate package')
    candidate = dict(app=app, repository=REPOSITORIES[app], candidate_validated=True,
                     published=False, filename=artifact.name, sha256=hashlib.sha256(artifact.read_bytes()).hexdigest(),
                     key_fingerprint=fingerprint(private), commit='a'*40, run_id=123)
    return config, app, artifact, candidate, public


def test_requires_explicit_approval(tmp_path, registered_test_apps):
    config, app, artifact, candidate, public = prepared(tmp_path)
    with pytest.raises(SigningError, match='onay'):
        sign_reviewed_candidate(config,app,artifact,candidate,public)
    assert not list(tmp_path.glob('*.sig'))


def test_signs_and_verifies_but_never_publishes(tmp_path, registered_test_apps):
    args = prepared(tmp_path)
    result = sign_reviewed_candidate(*args,operator_approved=True)
    assert result['signature_verified'] and not result['published'] and not result['release_eligible']


def test_refuses_modified_artifact(tmp_path, registered_test_apps):
    config, app, artifact, candidate, public = prepared(tmp_path)
    artifact.write_bytes(b'changed')
    with pytest.raises(SigningError,match='değişmiş'):
        sign_reviewed_candidate(config,app,artifact,candidate,public,operator_approved=True)


def test_refuses_wrong_app_or_fingerprint(tmp_path, registered_test_apps):
    config, app, artifact, candidate, public = prepared(tmp_path)
    candidate['key_fingerprint']='0'*64
    with pytest.raises(SigningError,match='parmak izi'):
        sign_reviewed_candidate(config,app,artifact,candidate,public,operator_approved=True)


def test_requires_independently_trusted_public_key(tmp_path, registered_test_apps):
    config,app,artifact,candidate,public=prepared(tmp_path)
    wrong = Ed25519PrivateKey.generate().public_key()
    public.write_bytes(wrong.public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
    with pytest.raises(Exception):
        sign_reviewed_candidate(config,app,artifact,candidate,public,operator_approved=True)


def test_wrong_trusted_key_does_not_leave_signature(tmp_path, registered_test_apps):
    config, app, artifact, candidate, public = prepared(tmp_path)
    other = Ed25519PrivateKey.generate().public_key()
    public.write_bytes(other.public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
    with pytest.raises(SigningError, match='eşleşmiyor'):
        sign_reviewed_candidate(config, app, artifact, candidate, public, operator_approved=True)
    assert not (tmp_path / 'build.zip.sig').exists()
    assert not (tmp_path / 'build.zip.sha256').exists()
