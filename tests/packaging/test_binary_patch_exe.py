"""r400 executable wrapper safety regression; mock PE is NOT Windows acceptance."""
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

from binary_patch_exe_builder import build_binary_patch_exe
from binary_patch_exe_runtime import verify_embedded_binary_candidate, main
from self_binary_patch_bundle import build_binary_patch_candidate


def _fixture(tmp_path):
    old, new, source, output, candidates = [tmp_path / x for x in ('old','new','source','out','candidates')]
    for folder in (old, new, source, output, candidates):
        folder.mkdir()
    (old / 'PackPilot.exe').write_bytes(b'MZold' * 30)
    (new / 'PackPilot.exe').write_bytes(b'MZnew' * 30)
    key = Ed25519PrivateKey.generate()
    secret = source / 'secret.pem'
    pub = source / 'publisher.pem'
    secret.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    pub.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    zip_, manifest, sig = build_binary_patch_candidate(old_root=old, new_root=new,
        base_version='1.3.24', target_version='1.3.25', signing_private_key=secret,
        pinned_public_key=pub, output_dir=candidates)
    payload = tmp_path / 'payload'
    payload.mkdir()
    for src, name in ((zip_, 'candidate.zip'), (manifest, 'candidate.json'),
                      (sig, 'candidate.json.sig'), (pub, 'publisher.pem')):
        (payload / name).write_bytes(src.read_bytes())
    return dict(candidate_zip=zip_, candidate_manifest=manifest, candidate_signature=sig,
                pinned_public_key=pub, signing_private_key=secret, output_dir=output,
                publisher_thumbprint='A'*40), payload


def test_verifies_signed_payload_without_claiming_installed_health(tmp_path):
    _, payload = _fixture(tmp_path)
    report = verify_embedded_binary_candidate(payload)
    assert report['file_count'] == 1
    assert report['baseline_disk_verified'] is False
    assert report['installation_enabled'] is False


def test_modified_archive_rejected(tmp_path):
    _, payload = _fixture(tmp_path)
    with (payload / 'candidate.zip').open('ab') as f:
        f.write(b'tampered')
    with pytest.raises((ValueError, Exception)):
        verify_embedded_binary_candidate(payload)


def test_wrong_key_pin_rejected(tmp_path):
    _, payload = _fixture(tmp_path)
    with pytest.raises(ValueError, match='sabitlenmiş'):
        verify_embedded_binary_candidate(payload, expected_key_sha256='0'*64)


def test_install_switch_not_supported():
    assert main(['--install']) == 2


def test_build_produces_signed_candidate_only(tmp_path):
    kwargs, _ = _fixture(tmp_path)
    def fake_build(cmd, path):
        assert '--windowed' in cmd and '--onefile' in cmd
        assert all('secret.pem' not in part for part in cmd)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'MZ' + b'X' * 100)
    files = build_binary_patch_exe(**kwargs, pyinstaller_runner=fake_build,
        authenticode_signer=lambda path: True, authenticode_verifier=lambda path: True)
    assert all(p.is_file() for p in files)
    manifest = json.loads(files[1].read_bytes())
    assert manifest['installation_enabled'] is False
    assert manifest['publication_authorized'] is False
    assert manifest['baseline_disk_verified'] is False
    with pytest.raises(ValueError, match='üzerine'):
        build_binary_patch_exe(**kwargs, pyinstaller_runner=fake_build,
            authenticode_signer=lambda path: True, authenticode_verifier=lambda path: True)


def test_failed_authenticode_does_not_deliver_files(tmp_path):
    kwargs, _ = _fixture(tmp_path)
    def fake_build(cmd, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'MZ' + b'X' * 100)
    with pytest.raises(ValueError, match='Authenticode'):
        build_binary_patch_exe(**kwargs, pyinstaller_runner=fake_build,
            authenticode_signer=lambda path: True, authenticode_verifier=lambda path: False)
    assert not list(kwargs['output_dir'].iterdir())
