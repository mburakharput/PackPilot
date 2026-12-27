import hashlib
import io
import json
import zipfile

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from delta_release import delta_names, inspect_delta_release, stage_delta_candidate


def setup(tmp_path):
    private = Ed25519PrivateKey.generate()
    public = private.public_key()
    pem = public.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    raw_public = public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    (tmp_path/'key.pub').write_bytes(pem)
    policy = tmp_path/'update-policy.json'
    policy.write_text(json.dumps({'schema': 1, 'app': 'PackPilot', 'repository': 'example/updates',
        'public_key': 'key.pub', 'key_sha256': hashlib.sha256(raw_public).hexdigest()}))
    file_new = b'new content'
    archive_io = io.BytesIO()
    with zipfile.ZipFile(archive_io, 'w') as z:
        z.writestr('resources/theme.txt', file_new)
    archive = archive_io.getvalue()
    doc = {'schema': 1, 'kind': 'delta', 'app': 'PackPilot', 'base_version': '1.3.24',
        'version': '1.3.25', 'tag': 'PackPilot-v1.3.25', 'archive_name': 'PackPilot-delta.zip',
        'archive_size': len(archive), 'archive_sha256': hashlib.sha256(archive).hexdigest(),
        'files': [{'path': 'resources/theme.txt', 'old_sha256': hashlib.sha256(b'old').hexdigest(),
                   'new_sha256': hashlib.sha256(file_new).hexdigest(), 'size': len(file_new)}]}
    delta_raw = json.dumps(doc, separators=(',', ':')).encode()
    signature = private.sign(delta_raw)
    full = {'manifest': {'app': 'PackPilot', 'version': '1.3.25', 'tag': 'PackPilot-v1.3.25'}}
    names = list(delta_names('PackPilot', '1.3.25')) + ['PackPilot-delta.zip']
    return policy, full, names, delta_raw, signature, archive


def test_no_delta_falls_back_to_full(tmp_path):
    p, full, names, raw, sig, arc = setup(tmp_path)
    assert inspect_delta_release(p, '1.3.24', full, ['setup.exe']) is None


def test_valid_signed_delta_is_selectable(tmp_path, monkeypatch):
    p, full, names, raw, sig, arc = setup(tmp_path)
    import delta_release
    monkeypatch.setattr(delta_release, 'asset_url', lambda policy, tag, name: name)
    reader = lambda url, limit: {names[0]: raw, names[1]: sig, 'PackPilot-delta.zip': arc}[url]
    result = inspect_delta_release(p, '1.3.24', full, names, fetch=reader)
    staged = stage_delta_candidate(p, '1.3.24', result, tmp_path/'stage', fetch=reader)
    assert (staged/'resources/theme.txt').read_bytes() == b'new content'

@pytest.mark.parametrize('assets', [['PackPilot-1.3.25-delta.json'],
    ['PackPilot-1.3.25-delta.json', 'PackPilot-1.3.25-delta.json.sig']*2])
def test_partial_or_duplicated_delta_fails_closed(tmp_path, assets):
    p, full, names, raw, sig, arc = setup(tmp_path)
    with pytest.raises(ValueError):
        inspect_delta_release(p, '1.3.24', full, assets)


def test_tampered_manifest_fails_closed(tmp_path, monkeypatch):
    p, full, names, raw, sig, arc = setup(tmp_path)
    import delta_release
    monkeypatch.setattr(delta_release, 'asset_url', lambda policy, tag, name: name)
    with pytest.raises(ValueError, match='imzası'):
        inspect_delta_release(p, '1.3.24', full, names,
            fetch=lambda url, limit: raw+b'!' if url == names[0] else sig)


def test_wrong_base_rejected(tmp_path, monkeypatch):
    p, full, names, raw, sig, arc = setup(tmp_path)
    import delta_release
    monkeypatch.setattr(delta_release, 'asset_url', lambda policy, tag, name: name)
    with pytest.raises(ValueError, match='başlangıç'):
        inspect_delta_release(p, '1.3.23', full, names,
            fetch=lambda url, limit: raw if url == names[0] else sig)


def test_changed_installed_base_rejected(tmp_path, monkeypatch):
    p, full, names, raw, sig, arc = setup(tmp_path)
    root = tmp_path/'installed'
    (root/'resources').mkdir(parents=True)
    (root/'resources/theme.txt').write_bytes(b'bad')
    import delta_release
    monkeypatch.setattr(delta_release, 'asset_url', lambda policy, tag, name: name)
    with pytest.raises(ValueError, match='değişmiş'):
        inspect_delta_release(p, '1.3.24', full, names, installed_root=root,
            fetch=lambda url, limit: raw if url == names[0] else sig)


def test_wrong_version_same_tag_rejected(tmp_path, monkeypatch):
    p, full, names, raw, sig, arc = setup(tmp_path)
    full['manifest']['version'] = '1.3.26'
    import delta_release
    monkeypatch.setattr(delta_release, 'asset_url', lambda policy, tag, name: name)
    with pytest.raises(ValueError):
        inspect_delta_release(p, '1.3.24', full, names,
            fetch=lambda url, limit: raw if url == names[0] else sig)
