import hashlib
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from delta_builder import build_resource_delta
from delta_update import verify_delta_manifest, stage_verified_delta
from common_release import plan


def setup(tmp_path):
    base, target, output = (tmp_path / n for n in ('base', 'target', 'out'))
    for folder in (base, target, output):
        folder.mkdir()
    key = Ed25519PrivateKey.generate()
    pub = key.public_key()
    (tmp_path / 'update.pub').write_bytes(pub.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    (tmp_path / 'private.pem').write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    raw = pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    policy = tmp_path / 'update-policy.json'
    policy.write_text(json.dumps({'schema': 1, 'app': 'PackPilot', 'public_key': 'update.pub',
                                  'key_sha256': hashlib.sha256(raw).hexdigest(),
                                  'repository': 'example/updates'}), encoding='utf-8')
    for folder, value in ((base, b'before'), (target, b'after')):
        (folder / 'themes').mkdir()
        (folder / 'themes' / 'main.qss').write_bytes(value)
    return base, target, output, policy, tmp_path / 'private.pem'


def generate(fixture):
    return build_resource_delta(fixture[0], fixture[1], fixture[3], '1.3.24', '1.3.25', fixture[4], fixture[2])


def test_signed_assets_can_be_read_by_existing_delta_consumer(tmp_path):
    parts = setup(tmp_path)
    archive, manifest, signature = generate(parts)
    assert archive.name == 'PackPilot-1.3.25-delta.zip'
    doc = verify_delta_manifest(manifest.read_bytes(), signature.read_bytes(), parts[3], '1.3.24')
    extracted = stage_verified_delta(archive.read_bytes(), doc, tmp_path / 'stage')
    assert (extracted / 'themes' / 'main.qss').read_bytes() == b'after'
    assert doc['files'][0]['old_sha256'] == hashlib.sha256(b'before').hexdigest()


def test_new_or_removed_file_rejected(tmp_path):
    parts = setup(tmp_path)
    (parts[1] / 'themes' / 'extra.qss').write_bytes(b'new')
    with pytest.raises(ValueError, match='ekleme/silme'):
        generate(parts)
    assert not list(parts[2].iterdir())


def test_private_key_must_match_pinned_policy(tmp_path):
    parts = setup(tmp_path)
    other = Ed25519PrivateKey.generate()
    parts[4].write_bytes(other.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    with pytest.raises(ValueError, match='eşleşmiyor'):
        generate(parts)


def test_links_rejected(tmp_path):
    parts = setup(tmp_path)
    try:
        (parts[1] / 'themes' / 'link.qss').symlink_to(parts[1] / 'themes' / 'main.qss')
    except OSError:
        pytest.skip('Symlink unavailable')
    with pytest.raises(ValueError, match='bağlantı'):
        generate(parts)


def test_no_change_or_wrong_version_rejected(tmp_path):
    parts = setup(tmp_path)
    (parts[1] / 'themes' / 'main.qss').write_bytes(b'before')
    with pytest.raises(ValueError, match='değişen dosya yok'):
        generate(parts)
    with pytest.raises(ValueError, match='yeni olmalı'):
        build_resource_delta(parts[0], parts[1], parts[3], '1.3.25', '1.3.24', parts[4], parts[2])


def test_refuse_replace_existing_assets(tmp_path):
    parts = setup(tmp_path)
    generate(parts)
    with pytest.raises(ValueError, match='zaten var'):
        generate(parts)


def test_executable_and_python_changes_never_enter_delta(tmp_path):
    parts = setup(tmp_path)
    (parts[0] / 'PackPilot.exe').write_bytes(b'old-exe')
    (parts[1] / 'PackPilot.exe').write_bytes(b'new-exe')
    with pytest.raises(ValueError, match='tam Setup'):
        generate(parts)


def test_unsafe_paths_rejected(tmp_path):
    parts = setup(tmp_path)
    (parts[1] / 'themes' / 'CON.txt').write_bytes(b'a')
    with pytest.raises(ValueError, match='yolu'):
        generate(parts)


def test_publish_integration_exposes_assets_through_existing_additional_parameter():
    from common_release_job import prepare_resource_delta_assets, release_plan, draft
    import inspect
    assert 'additional' in inspect.signature(release_plan).parameters
    assert 'additional' in inspect.signature(draft).parameters
    assert 'signing_key' in inspect.signature(prepare_resource_delta_assets).parameters


def test_no_hidden_or_unsupported_resource_changes(tmp_path):
    parts = setup(tmp_path)
    for folder, data in ((parts[0], b'old'), (parts[1], b'new')):
        (folder / 'resources').mkdir()
        (folder / 'resources' / 'logic.py').write_bytes(data)
    with pytest.raises(ValueError, match='tam Setup'):
        generate(parts)
