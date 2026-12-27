import pytest

pytestmark = pytest.mark.usefixtures("registered_test_apps")
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from github_sync import REPOSITORIES
from signing_attestation import canonical_payload
from quarantine_attestation_review import review_quarantined_attestation, QuarantineAttestationError
from tests.integration.test_transfer_inbox import kwargs


def setup(tmp_path):
    folder = tmp_path / 'incoming'
    folder.mkdir()
    params = kwargs(folder)
    app, commit, run_id = params['app'], params['commit'], params['run_id']
    key = Ed25519PrivateKey.generate()
    pem = key.public_key().public_bytes(serialization.Encoding.PEM,
                                        serialization.PublicFormat.SubjectPublicKeyInfo)
    claims = dict(schema=2, app=app, repository=REPOSITORIES[app],
                  commit=commit, run_id=run_id,
                  artifact_sha256=params['trusted_artifact_sha256'],
                  report_sha256=params['trusted_report_sha256'], test_count=1,
                  tests_passed=True, runner_isolated=True,
                  builder_identity='external-verifier')
    params.update(quarantine_folder=params.pop('folder'), claims=claims,
                  signature=key.sign(canonical_payload(claims)),
                  trusted_verifier_pem=pem,
                  expected_builder_identity='external-verifier')
    return params, key


def test_verified_handoff_still_cannot_sign_or_publish(tmp_path):
    params, _ = setup(tmp_path)
    result = review_quarantined_attestation(**params)
    assert result['signed_report_bound'] and result['attestation_signature_verified']
    assert not result['signing_allowed'] and not result['release_eligible']
    assert not result['runner_isolation_proven']


@pytest.mark.parametrize('field,value', [
    ('report_sha256', '0' * 64), ('artifact_sha256', '0' * 64),
    ('test_count', 2), ('schema', 1), ('commit', 'b' * 40),
])
def test_rejects_modified_claims(tmp_path, field, value):
    params, _ = setup(tmp_path)
    params['claims'] = dict(params['claims'], **{field: value})
    with pytest.raises(QuarantineAttestationError):
        review_quarantined_attestation(**params)


def test_rejects_wrong_attestation_key(tmp_path):
    params, _ = setup(tmp_path)
    other = Ed25519PrivateKey.generate()
    params['trusted_verifier_pem'] = other.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    with pytest.raises(QuarantineAttestationError):
        review_quarantined_attestation(**params)


def test_rejects_mutated_quarantine_report(tmp_path):
    params, _ = setup(tmp_path)
    (params['quarantine_folder'] / 'test.xml').write_bytes(b'changed')
    with pytest.raises(QuarantineAttestationError):
        review_quarantined_attestation(**params)
