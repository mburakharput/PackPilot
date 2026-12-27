"""Headless producer-contract tests. Fake PE is NOT a Windows acceptance test."""
import hashlib
import json
from pathlib import Path

import pytest

from delivery_delta_builder import build_signed_delivery_delta
from delivery_patch_exe_builder import build_signed_patch_exe, verify_signed_patch_exe
from delivery_patch_exe_runtime import verify_embedded_patch, main
from tests.security.test_signed_delivery_delta import ctx

THUMB = 'A' * 40


def inputs(tmp_path):
    data = ctx.__wrapped__(tmp_path)
    delta = build_signed_delivery_delta(**data)
    other = tmp_path / 'patch_out'
    other.mkdir()
    cap, sig = tmp_path / 'capability.json', tmp_path / 'capability.json.sig'
    cap.write_bytes(data['capability_raw'])
    sig.write_bytes(data['capability_signature'])
    return dict(delta_zip=delta[0], delta_manifest=delta[1], delta_signature=delta[2],
                capability_raw=cap, capability_signature=sig,
                pinned_public_key=data['pinned_public_key'],
                signing_private_key=data['signing_private_key'],
                installed_updater=data['installed_updater'],
                app_id=data['app_id'], base_version=data['base_version'],
                target_version=data['target_version'], output_dir=other,
                publisher_thumbprint=THUMB)


def fake_freeze(command, destination):
    # Only simulates output path creation; it does NOT prove freezing behavior.
    assert '--onefile' in command
    assert any('patch_payload' in arg for arg in command)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(b'MZ' + b'PE simulated for tests only.' * 4)


def fake_verify(file):
    assert Path(file).read_bytes().startswith(b'MZ')
    return True


def build(data):
    return build_signed_patch_exe(**data, pyinstaller_runner=fake_freeze,
                                  authenticode_signer=fake_verify,
                                  authenticode_verifier=fake_verify)


def verify(assets, data):
    return verify_signed_patch_exe(patch_exe=assets[0], patch_manifest=assets[1],
                                   patch_signature=assets[2],
                                   pinned_public_key=data['pinned_public_key'],
                                   publisher_thumbprint=THUMB,
                                   authenticode_verifier=fake_verify,
                                   app_id='org.demo.app', base_version='1.0.0',
                                   target_version='1.0.1')


def test_signed_patch_contract_and_detached_verification(tmp_path):
    data = inputs(tmp_path)
    assets = build(data)
    assert all(p.exists() for p in assets)
    doc = verify(assets, data)
    assert doc['installation_enabled'] is False
    assert doc['sha256'] == hashlib.sha256(assets[0].read_bytes()).hexdigest()
    assert doc['delta_manifest_sha256'] == hashlib.sha256(data['delta_manifest'].read_bytes()).hexdigest()


def test_runtime_embedded_signatures_and_no_private_key(tmp_path):
    data = inputs(tmp_path)
    bundle = tmp_path / 'payload'
    bundle.mkdir()
    for item, dest in ((data['delta_zip'], 'delta.zip'),
                       (data['delta_manifest'], 'delta.json'),
                       (data['delta_signature'], 'delta.json.sig'),
                       (data['capability_raw'], 'capability.json'),
                       (data['capability_signature'], 'capability.json.sig'),
                       (data['pinned_public_key'], 'publisher.pem')):
        (bundle / dest).write_bytes(item.read_bytes())
    assert set(p.name for p in bundle.iterdir()) == set(__import__('delivery_patch_exe_runtime').FILES)
    result = verify_embedded_patch(bundle)
    assert result['app_id'] == 'org.demo.app' and result['file_count'] == 1
    (bundle / 'delta.json.sig').write_bytes(b'X'*64)
    with pytest.raises(ValueError, match='imzası'):
        verify_embedded_patch(bundle)


def test_refuses_install_flag():
    assert main(['--install']) == 2


def test_patch_exe_output_mutation_rejected(tmp_path):
    data = inputs(tmp_path)
    assets = build(data)
    assets[0].write_bytes(assets[0].read_bytes() + b'tamper')
    with pytest.raises(ValueError, match='özeti'):
        verify(assets, data)


def test_patch_manifest_signature_mutation_rejected(tmp_path):
    data = inputs(tmp_path)
    assets = build(data)
    assets[1].write_bytes(assets[1].read_bytes().replace(b'"installation_enabled":false', b'"installation_enabled":true'))
    with pytest.raises(ValueError, match='imzası'):
        verify(assets, data)


def test_pinned_authenticode_thumbprint_required(tmp_path):
    data = inputs(tmp_path)
    data['publisher_thumbprint'] = '0' * 39
    with pytest.raises(ValueError, match='parmak izi'):
        build(data)


def test_wrong_signing_private_key_rejected_without_outputs(tmp_path):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    data = inputs(tmp_path)
    wrong = Ed25519PrivateKey.generate()
    data['signing_private_key'].write_bytes(wrong.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()))
    with pytest.raises(ValueError, match='ait değil'):
        build(data)
    assert not list(data['output_dir'].iterdir())


def test_failed_signing_leaves_no_output(tmp_path):
    data = inputs(tmp_path)
    with pytest.raises(ValueError, match='Authenticode'):
        build_signed_patch_exe(**data, pyinstaller_runner=fake_freeze,
                               authenticode_signer=lambda _: False,
                               authenticode_verifier=fake_verify)
    assert not list(data['output_dir'].iterdir())


def test_duplicate_output_refused(tmp_path):
    data = inputs(tmp_path)
    build(data)
    with pytest.raises(ValueError, match='zaten var'):
        build(data)


def test_patch_contract_requires_independent_capability():
    from build_contracts import resolve_contract
    with pytest.raises(ValueError, match='gerekli'):
        resolve_contract('patch_exe', {'full':True,'delta':True,'patch_exe':False},
                         app_id='org.demo.app', base_version='1.0.0',
                         target_version='1.0.1')
