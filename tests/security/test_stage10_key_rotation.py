import hashlib
import json
import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import secure_update as update
from packpilot_core.errors import SecurityError
from packpilot_core.services import key_rotation_service as rotation
from packpilot_core.services.security_service import create_key_rotation_attestation, verify_key_rotation_attestation
from tests.security.test_secure_update import bundle  # noqa: F401


def _sign(bundle, tmp_path, old, target, seq, version, app=None):
    keyfile = tmp_path / 'k.key'
    keyfile.write_bytes(old.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()))
    pem = target.public_key().public_bytes(ser.Encoding.PEM, ser.PublicFormat.SubjectPublicKeyInfo)
    return create_key_rotation_attestation(keyfile, pem, app_id=app or bundle.policy['app'],
                                           sequence=seq, bridge_version=version)


def test_preview_is_read_only_and_apply_needs_approval(bundle, tmp_path):
    new = Ed25519PrivateKey.generate()
    doc = _sign(bundle, tmp_path, bundle.key, new, 1, '1.3.19')
    before = bundle.path.read_bytes()
    info = rotation.preview(bundle.path, doc, installed_version='1.3.19')
    assert info['sequence'] == 1 and info['old_fingerprint'] != info['new_fingerprint']
    assert bundle.path.read_bytes() == before
    with pytest.raises(SecurityError):
        rotation.apply(bundle.path, doc, installed_version='1.3.19', approved=False)
    assert bundle.path.read_bytes() == before
    rotation.apply(bundle.path, doc, installed_version='1.3.19', approved=True)
    policy, key = update.load_policy(bundle.path)
    assert len(policy['manifest_rotations']) == 1
    assert rotation.active_fingerprint(bundle.path) == info['new_fingerprint']


def test_unauthorized_wrong_app_wrong_version_and_schema1_rejected(bundle, tmp_path):
    stranger = Ed25519PrivateKey.generate()
    new = Ed25519PrivateKey.generate()
    before = bundle.path.read_bytes()
    with pytest.raises(SecurityError):
        rotation.preview(bundle.path, _sign(bundle, tmp_path, stranger, new, 1, '1.3.19'), installed_version='1.3.19')
    with pytest.raises(SecurityError):
        rotation.preview(bundle.path, _sign(bundle, tmp_path, bundle.key, new, 1, '1.3.19', app='other'), installed_version='1.3.19')
    with pytest.raises(SecurityError):
        rotation.preview(bundle.path, _sign(bundle, tmp_path, bundle.key, new, 1, '1.3.19'), installed_version='1.3.18')
    legacy = create_key_rotation_attestation(_keyfile(bundle, tmp_path), new.public_key().public_bytes(
        ser.Encoding.PEM, ser.PublicFormat.SubjectPublicKeyInfo), app_id=bundle.policy['app'])
    with pytest.raises(SecurityError):
        rotation.preview(bundle.path, legacy, installed_version='1.3.19')
    assert bundle.path.read_bytes() == before


def _keyfile(bundle, tmp_path):
    p = tmp_path / 'legacy.key'
    p.write_bytes(bundle.key.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()))
    return p


def test_replay_rollback_to_old_key_and_sequence_gap_rejected(bundle, tmp_path):
    new = Ed25519PrivateKey.generate()
    rotation.apply(bundle.path, _sign(bundle, tmp_path, bundle.key, new, 1, '1.3.19'),
                   installed_version='1.3.19', approved=True)
    snapshot = bundle.path.read_bytes()
    replay = _sign(bundle, tmp_path, bundle.key, new, 1, '1.3.19')
    with pytest.raises(SecurityError):
        rotation.preview(bundle.path, replay, installed_version='1.3.19')
    back = _sign(bundle, tmp_path, new, bundle.key, 2, '1.3.20')
    with pytest.raises(SecurityError):
        rotation.preview(bundle.path, back, installed_version='1.3.20')
    third = Ed25519PrivateKey.generate()
    gap = _sign(bundle, tmp_path, new, third, 3, '1.3.20')
    with pytest.raises(SecurityError):
        rotation.preview(bundle.path, gap, installed_version='1.3.20')
    assert bundle.path.read_bytes() == snapshot


def test_manifest_schema_1_contract_still_verified_with_new_key(bundle, tmp_path):
    new = Ed25519PrivateKey.generate()
    rotation.apply(bundle.path, _sign(bundle, tmp_path, bundle.key, new, 1, '1.3.19'),
                   installed_version='1.3.19', approved=True)
    policy, key = update.load_policy(bundle.path)
    data = update.verify_manifest(bundle.raw, new.sign(bundle.raw).hex().encode(), policy, key, '1.3.19')
    assert data['schema'] == 1


def test_two_step_bridge_chain_and_manifest_key_replacement(bundle, tmp_path):
    first = Ed25519PrivateKey.generate()
    second = Ed25519PrivateKey.generate()
    rotation.apply(bundle.path, _sign(bundle, tmp_path, bundle.key, first, 1, '1.3.19'),
                   installed_version='1.3.19', approved=True)
    second_attestation = _sign(bundle, tmp_path, first, second, 2, '1.3.20')
    first_public = first.public_key().public_bytes(ser.Encoding.PEM, ser.PublicFormat.SubjectPublicKeyInfo)
    verify_key_rotation_attestation(second_attestation, first_public, expected_app_id=bundle.policy['app'])
    rotation.apply(bundle.path, second_attestation, installed_version='1.3.20', approved=True)
    policy, active = update.load_policy(bundle.path)
    assert len(policy['manifest_rotations']) == 2
    expected = hashlib.sha256(second.public_key().public_bytes(
        ser.Encoding.Raw, ser.PublicFormat.Raw)).hexdigest()
    assert rotation.active_fingerprint(bundle.path) == expected

    # Only the final key authorizes a new update after the second bridge.
    fresh = json.loads(bundle.raw)
    fresh['version'] = '1.3.21'
    fresh['tag'] = policy['app'] + '-v1.3.21'
    raw = json.dumps(fresh, sort_keys=True, separators=(',', ':')).encode()
    active.verify(second.sign(raw), raw)
    update.verify_manifest(raw, second.sign(raw).hex().encode(), policy, active, '1.3.20')
    with pytest.raises(InvalidSignature):
        update.verify_manifest(raw, bundle.key.sign(raw).hex().encode(), policy, active, '1.3.20')
    with pytest.raises(ValueError):
        update.verify_manifest(raw, second.sign(raw).hex().encode(), policy, active, '1.3.19')


def test_tampered_rotation_chain_does_not_replace_root_trust(bundle, tmp_path):
    new = Ed25519PrivateKey.generate()
    rotation.apply(bundle.path, _sign(bundle, tmp_path, bundle.key, new, 1, '1.3.19'),
                   installed_version='1.3.19', approved=True)
    policy_before, active_before = update.load_policy(bundle.path)
    damaged = json.loads(bundle.path.read_text(encoding='utf-8'))
    damaged['manifest_rotations'][0]['payload']['bridge_version'] = '1.3.20'
    bundle.path.write_text(json.dumps(damaged), encoding='utf-8')
    with pytest.raises(ValueError):
        update.load_policy(bundle.path)
    # The original pinned root remains unchanged; a fresh valid policy can
    # still be verified with the root and rotation chain rebuilt from it.
    bundle.path.write_text(json.dumps(policy_before), encoding='utf-8')
    policy_after, active_after = update.load_policy(bundle.path)
    assert policy_after['key_sha256'] == policy_before['key_sha256']
    assert active_after == active_before


def test_failed_atomic_trust_write_keeps_old_policy(bundle, tmp_path, monkeypatch):
    from packpilot_core import storage
    new = Ed25519PrivateKey.generate()
    document = _sign(bundle, tmp_path, bundle.key, new, 1, '1.3.19')
    before = bundle.path.read_bytes()
    def fail_write(*args, **kwargs):
        raise OSError('simulated atomic replace failure')
    monkeypatch.setattr(storage, 'atomic_write_json', fail_write)
    with pytest.raises(OSError):
        rotation.apply(bundle.path, document, installed_version='1.3.19', approved=True)
    assert bundle.path.read_bytes() == before
    policy, key = update.load_policy(bundle.path)
    assert not policy.get('manifest_rotations')
    assert key.public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw) == bundle.key.public_key().public_bytes(
        ser.Encoding.Raw, ser.PublicFormat.Raw)


def test_document_loader_limits_and_ui_wiring(tmp_path):
    big = tmp_path / 'big.json'
    big.write_text(json.dumps({'x': 'a' * (rotation.MAX_DOCUMENT + 1)}), encoding='utf-8')
    with pytest.raises(SecurityError):
        rotation.load_document(big)
    from packpilot_core.ui import engineering_center_panel as panel
    import inspect
    src = inspect.getsource(panel)
    assert 'engineeringKeyRotationBtn' in src and 'approved=True' in src
