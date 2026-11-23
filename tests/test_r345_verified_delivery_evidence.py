import hashlib
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from delivery_evidence import trusted_capability, compare_installed_layouts, verified_delivery_capabilities
from delivery_mode_policy import choose_delivery


@pytest.fixture
def case(tmp_path):
    old, new = tmp_path/'old', tmp_path/'new'
    for root, value in ((old, 'old'), (new, 'new')):
        (root/'resources').mkdir(parents=True)
        (root/'resources'/'theme.json').write_text(value)
        (root/'app.exe').write_bytes(b'fixed-exe')
    updater = tmp_path/'updater.exe'
    updater.write_bytes(b'fake-test-updater')
    private = Ed25519PrivateKey.generate()
    pub = tmp_path/'trusted.pem'
    pub.write_bytes(private.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    data = {'schema': 1, 'app_id': 'org.demo.app', 'base_version': '1.0.0',
            'target_version': '1.0.1', 'file_scope': ['resources'],
            'updater': 'installed-transactional-v1',
            'updater_sha256': hashlib.sha256(updater.read_bytes()).hexdigest()}
    raw = json.dumps(data, sort_keys=True).encode()
    return old, new, updater, private, pub, data, raw


def verify(case, **overrides):
    old, new, updater, private, pub, data, raw = case
    args = {'raw': raw, 'signature': private.sign(raw), 'public_key': pub,
            'app_id': 'org.demo.app', 'base_version': '1.0.0', 'target_version': '1.0.1',
            'old_root': old, 'new_root': new, 'installed_updater': updater}
    args.update(overrides)
    return verified_delivery_capabilities(**args)


def test_valid_signed_capability_yields_delta_only(case):
    assert verify(case) == {'full': True, 'delta': True, 'patch_exe': False}
    assert choose_delivery('auto', verify(case)) == ('delta',)
    assert choose_delivery('full_patch', verify(case)) == ('full', 'delta')
    with pytest.raises(ValueError):
        choose_delivery('patch_exe', verify(case))


def test_bad_signature_rejected(case):
    with pytest.raises(ValueError, match='imzası'):
        verify(case, signature=b'0'*64)


def test_wrong_app_rejected(case):
    with pytest.raises(ValueError, match='kimliği'):
        verify(case, app_id='org.different.app')


def test_wrong_versions_rejected(case):
    with pytest.raises(ValueError, match='sürüm çiftine'):
        verify(case, target_version='1.0.2')


def test_changed_executable_requires_full_setup(case):
    case[1].joinpath('app.exe').write_bytes(b'new-exe')
    with pytest.raises(ValueError, match='tam Setup'):
        verify(case)


def test_added_file_requires_full_setup(case):
    (case[1]/'resources'/'added.json').write_text('new')
    with pytest.raises(ValueError, match='eklendi/silindi'):
        verify(case)


def test_missing_updater_rejected(case):
    case[2].unlink()
    with pytest.raises(ValueError, match='bulunamadı'):
        verify(case)


def test_tampered_updater_rejected(case):
    case[2].write_bytes(b'tampered')
    with pytest.raises(ValueError, match='özeti'):
        verify(case)


def test_unsafe_scope_rejected(case):
    old,new,updater,private,pub,data,raw = case
    data['file_scope'] = ['resources', 'bin']
    raw = json.dumps(data, sort_keys=True).encode()
    with pytest.raises(ValueError, match='kapsam'):
        verify(case, raw=raw, signature=private.sign(raw))


def test_forged_unsigned_scope_rejected(case):
    old,new,updater,private,pub,data,raw = case
    data['file_scope'] = ['themes']
    with pytest.raises(ValueError, match='imzası'):
        verify(case, raw=json.dumps(data).encode())


def test_symlink_rejected(case, tmp_path):
    old,new,updater,private,pub,data,raw = case
    (new/'resources'/'link.json').symlink_to(tmp_path/'nowhere')
    with pytest.raises(ValueError):
        verify(case)


def test_case_conflict_rejected(case, monkeypatch):
    import delivery_evidence as evidence
    new = case[1]
    alternate = new / 'resources' / 'THEME.json'
    if alternate.exists():
        # Windows resolves both spellings to one real file; inject the
        # conflicting directory listing instead of overwriting the fixture.
        original = type(new).rglob
        def duplicate_inventory(path, pattern):
            entries = list(original(path, pattern))
            if path == new and pattern == '*':
                entries.append(alternate)
            return iter(entries)
        monkeypatch.setattr(type(new), 'rglob', duplicate_inventory)
    else:
        alternate.write_text('collision')
    with pytest.raises(ValueError, match='çakışması'):
        verify(case)


def test_no_change_rejected(case):
    (case[1]/'resources'/'theme.json').write_text('old')
    with pytest.raises(ValueError, match='değişiklik yok'):
        verify(case)


def test_no_silent_fallback_on_bad_capability(case):
    with pytest.raises(ValueError):
        verify(case, raw=b'{}')
