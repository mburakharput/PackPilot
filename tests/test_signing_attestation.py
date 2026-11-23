import hashlib
import pytest

pytestmark = pytest.mark.usefixtures("registered_test_apps")
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from github_sync import REPOSITORIES
from signing_attestation import verify_attestation, canonical_payload, AttestationError


def fixture(tmp_path):
    app = next(iter(REPOSITORIES))
    pkg = tmp_path / 'candidate.zip'
    pkg.write_bytes(b'actual bytes')
    claims = dict(schema=1, app=app, repository=REPOSITORIES[app], commit='a'*40,
                  run_id=17, artifact_sha256=hashlib.sha256(pkg.read_bytes()).hexdigest(),
                  tests_passed=True, runner_isolated=True, builder_identity='independent-attestor')
    key = Ed25519PrivateKey.generate()
    pub = key.public_key().public_bytes(serialization.Encoding.PEM,
                                        serialization.PublicFormat.SubjectPublicKeyInfo)
    sig = key.sign(canonical_payload(claims))
    kw = dict(app=app, artifact=pkg, claims=claims, signature=sig,
              trusted_verifier_pem=pub, expected_commit='a'*40, expected_run_id=17,
              expected_builder_identity='independent-attestor')
    return kw, key


def test_valid_signature_does_not_authorize_signing(tmp_path):
    kw, _ = fixture(tmp_path)
    out = verify_attestation(**kw)
    assert out['attestation_signature_verified'] and not out['signing_allowed']

@pytest.mark.parametrize('change', [
    {'tests_passed': False}, {'runner_isolated': False}, {'run_id': 18},
    {'repository': 'other/repo'}, {'artifact_sha256': '0'*64},
    {'builder_identity': 'impostor'}, {'schema': 2}, {'unexpected': True},
])
def test_mutated_claim_rejected(tmp_path, change):
    kw, _ = fixture(tmp_path)
    kw['claims'] = dict(kw['claims'], **change)
    with pytest.raises(AttestationError):
        verify_attestation(**kw)


def test_wrong_trust_root_rejected(tmp_path):
    kw, _ = fixture(tmp_path)
    other = Ed25519PrivateKey.generate()
    kw['trusted_verifier_pem'] = other.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    with pytest.raises(AttestationError):
        verify_attestation(**kw)


def test_modified_file_rejected(tmp_path):
    kw, _ = fixture(tmp_path)
    kw['artifact'].write_bytes(b'changed after attestation')
    with pytest.raises(AttestationError):
        verify_attestation(**kw)


def test_wrong_expected_run_rejected(tmp_path):
    kw, _ = fixture(tmp_path)
    kw['expected_run_id'] = 99
    with pytest.raises(AttestationError):
        verify_attestation(**kw)


def test_symlink_rejected(tmp_path):
    kw, _ = fixture(tmp_path)
    link = tmp_path / 'linked.zip'
    link.symlink_to(kw['artifact'])
    kw['artifact'] = link
    with pytest.raises(AttestationError):
        verify_attestation(**kw)
