import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from self_binary_patch_bundle import build_binary_patch_candidate, verify_binary_patch_candidate


def fixture(tmp_path):
    old, new, output, keys = (tmp_path / p for p in ('old', 'new', 'out', 'keys'))
    for p in (old, new, output, keys):
        p.mkdir()
    (old / 'PackPilot.exe').write_bytes(b'MZ-old-app')
    (new / 'PackPilot.exe').write_bytes(b'MZ-new-app')
    (old / 'engine.dll').write_bytes(b'MZ-old-dll')
    (new / 'engine.dll').write_bytes(b'MZ-new-dll')
    private = Ed25519PrivateKey.generate()
    secret, public = keys / 'private.pem', keys / 'public.pem'
    secret.write_bytes(private.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    public.write_bytes(private.public_key().public_bytes(serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo))
    return old, new, output, secret, public


def make(tmp_path):
    old, new, out, secret, public = fixture(tmp_path)
    paths = build_binary_patch_candidate(old_root=old, new_root=new,
        base_version='1.3.24', target_version='1.3.25',
        signing_private_key=secret, pinned_public_key=public, output_dir=out)
    return old, new, paths, secret, public


def verify(old, paths, public):
    return verify_binary_patch_candidate(archive=paths[0].read_bytes(),
        manifest=paths[1].read_bytes(), signature=paths[2].read_bytes(),
        pinned_public_key=public, old_root=old)


def test_signed_exe_and_dll_candidate_is_read_only(tmp_path):
    old, new, paths, secret, public = make(tmp_path)
    doc = json.loads(paths[1].read_bytes())
    assert {p['path'] for p in doc['files']} == {'PackPilot.exe', 'engine.dll'}
    assert verify(old, paths, public)['installation_enabled'] is False
    assert (old / 'PackPilot.exe').read_bytes() == b'MZ-old-app'
    assert not any('PRIVATE KEY' in p.read_text(errors='ignore') for p in paths)


def test_changed_base_rejected(tmp_path):
    old, new, paths, secret, public = make(tmp_path)
    (old / 'PackPilot.exe').write_bytes(b'MZ-modified')
    with pytest.raises(ValueError, match='temel sürümü'):
        verify(old, paths, public)


def test_tampered_payload_rejected(tmp_path):
    old, new, paths, secret, public = make(tmp_path)
    with pytest.raises(ValueError, match='bütünlüğü'):
        verify_binary_patch_candidate(archive=paths[0].read_bytes() + b'x',
            manifest=paths[1].read_bytes(), signature=paths[2].read_bytes(),
            pinned_public_key=public, old_root=old)


def test_tampered_manifest_rejected(tmp_path):
    old, new, paths, secret, public = make(tmp_path)
    with pytest.raises(Exception):
        verify_binary_patch_candidate(archive=paths[0].read_bytes(),
            manifest=paths[1].read_bytes().replace(b'1.3.25', b'1.3.26'),
            signature=paths[2].read_bytes(), pinned_public_key=public, old_root=old)


def test_other_publisher_rejected(tmp_path):
    old, new, paths, secret, public = make(tmp_path)
    stranger = Ed25519PrivateKey.generate().public_key()
    public.write_bytes(stranger.public_bytes(serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo))
    with pytest.raises(Exception):
        verify(old, paths, public)


def test_added_file_requires_full_setup(tmp_path):
    old, new, out, secret, public = fixture(tmp_path)
    (new / 'additional.dll').write_bytes(b'new')
    with pytest.raises(ValueError, match='tam Setup'):
        build_binary_patch_candidate(old_root=old, new_root=new,
            base_version='1.3.24', target_version='1.3.25',
            signing_private_key=secret, pinned_public_key=public, output_dir=out)


def test_protected_updater_never_patchable(tmp_path):
    old, new, out, secret, public = fixture(tmp_path)
    (old / 'PackPilot-Updater.exe').write_bytes(b'MZ-old')
    (new / 'PackPilot-Updater.exe').write_bytes(b'MZ-new')
    with pytest.raises(ValueError, match='Korunan'):
        build_binary_patch_candidate(old_root=old, new_root=new,
            base_version='1.3.24', target_version='1.3.25',
            signing_private_key=secret, pinned_public_key=public, output_dir=out)


def test_existing_output_never_overwritten(tmp_path):
    old, new, paths, secret, public = make(tmp_path)
    with pytest.raises(ValueError, match='üzerine'):
        build_binary_patch_candidate(old_root=old, new_root=new,
            base_version='1.3.24', target_version='1.3.25',
            signing_private_key=secret, pinned_public_key=public, output_dir=paths[0].parent)
