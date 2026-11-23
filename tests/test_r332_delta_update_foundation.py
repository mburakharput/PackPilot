import hashlib
import io
import json
import zipfile
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from delta_update import safe_relative_path, stage_verified_delta, verify_delta_manifest, check_installed_base


def fixture(tmp_path):
    key = Ed25519PrivateKey.generate()
    pub = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    raw_key = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    (tmp_path/'key.pub').write_bytes(pub)
    policy = tmp_path/'update-policy.json'
    policy.write_text(json.dumps({'schema': 1, 'app': 'PackPilot', 'repository': 'example/updates', 'public_key': 'key.pub', 'key_sha256': hashlib.sha256(raw_key).hexdigest()}))
    content = b'updated data'
    payload = io.BytesIO()
    with zipfile.ZipFile(payload, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('resources/config.txt', content)
    archive = payload.getvalue()
    doc = {'schema': 1, 'kind': 'delta', 'app': 'PackPilot', 'base_version': '1.3.24', 'version': '1.3.25', 'tag': 'PackPilot-v1.3.25', 'archive_name': 'PackPilot-delta.zip', 'archive_size': len(archive), 'archive_sha256': hashlib.sha256(archive).hexdigest(), 'files': [{'path': 'resources/config.txt', 'old_sha256': hashlib.sha256(b'old data').hexdigest(), 'new_sha256': hashlib.sha256(content).hexdigest(), 'size': len(content)}]}
    raw = json.dumps(doc, separators=(',', ':')).encode()
    return key, policy, doc, raw, archive


def test_delta_manifest_and_staging(tmp_path):
    key, policy, doc, raw, archive = fixture(tmp_path)
    verified = verify_delta_manifest(raw, key.sign(raw), policy, '1.3.24')
    result = stage_verified_delta(archive, verified, tmp_path/'staging')
    assert (result/'resources'/'config.txt').read_bytes() == b'updated data'


def test_bad_signature_rejected(tmp_path):
    key, policy, doc, raw, archive = fixture(tmp_path)
    with pytest.raises(ValueError, match='imzası'):
        verify_delta_manifest(raw, b'\0'*64, policy, '1.3.24')


def test_wrong_base_rejected(tmp_path):
    key, policy, doc, raw, archive = fixture(tmp_path)
    with pytest.raises(ValueError, match='başlangıç sürümü'):
        verify_delta_manifest(raw, key.sign(raw), policy, '1.3.23')


@pytest.mark.parametrize('path', ['../escape', '/root/file', 'C:/file', 'dir\\file', 'a/../b', 'a//b', 'bad./x', 'a/x ', 'a/./file', 'CON/file', 'folder/COM1.txt'])
def test_unsafe_paths(path):
    with pytest.raises(ValueError):
        safe_relative_path(path)


def test_tampered_archive_rejected(tmp_path):
    key, policy, doc, raw, archive = fixture(tmp_path)
    with pytest.raises(ValueError, match='SHA-256'):
        stage_verified_delta(archive+b'!', doc, tmp_path/'staging')


def test_no_installed_files_changed(tmp_path):
    key, policy, doc, raw, archive = fixture(tmp_path)
    installed = tmp_path/'installed'
    installed.mkdir()
    (installed/'config.txt').write_bytes(b'old data')
    stage_verified_delta(archive, doc, tmp_path/'staging')
    assert (installed/'config.txt').read_bytes() == b'old data'


def test_installed_base_hash_required(tmp_path):
    key, policy, doc, raw, archive = fixture(tmp_path)
    installed = tmp_path/'installed'
    (installed/'resources').mkdir(parents=True)
    target = installed/'resources'/'config.txt'
    target.write_bytes(b'old data')
    assert check_installed_base(doc, installed)
    target.write_bytes(b'changed')
    with pytest.raises(ValueError, match='değişmiş'):
        check_installed_base(doc, installed)
