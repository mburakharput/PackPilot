"""Signed 3rd-party delta consumer: does not install without Windows stop proof."""
import hashlib
import json
import zipfile

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from delivery_delta_builder import build_signed_delivery_delta
from delivery_delta_consumer import prepare_signed_delivery_transaction
from delta_transaction import apply_transaction, rollback_transaction, _read


@pytest.fixture
def fixture(tmp_path):
    old, new, installed, output, work = (tmp_path / name for name in ('old', 'new', 'installed', 'out', 'tx'))
    for root, content in ((old, 'old'), (new, 'new'), (installed, 'old')):
        (root / 'resources').mkdir(parents=True)
        (root / 'resources' / 'palette.json').write_text(content)
        (root / 'app.exe').write_bytes(b'original exe')
    output.mkdir()
    work.mkdir()
    updater = installed / 'Updater.exe'
    updater.write_bytes(b'trusted fixture helper')
    private = Ed25519PrivateKey.generate()
    priv, pub = tmp_path / 'private.pem', tmp_path / 'public.pem'
    priv.write_bytes(private.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    pub.write_bytes(private.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    cap = {'schema': 1, 'app_id': 'org.demo.app', 'base_version': '1.0.0', 'target_version': '1.0.1',
           'file_scope': ['resources'], 'updater': 'installed-transactional-v1',
           'updater_sha256': hashlib.sha256(updater.read_bytes()).hexdigest()}
    raw = json.dumps(cap).encode()
    bundle = build_signed_delivery_delta(
        app_id='org.demo.app', base_version='1.0.0', target_version='1.0.1',
        old_root=old, new_root=new, installed_updater=updater, capability_raw=raw,
        capability_signature=private.sign(raw), pinned_public_key=pub,
        signing_private_key=priv, output_dir=output)
    args = dict(archive=bundle[0].read_bytes(), manifest_raw=bundle[1].read_bytes(),
                manifest_signature=bundle[2].read_bytes(), pinned_public_key=pub,
                app_id='org.demo.app', base_version='1.0.0', target_version='1.0.1',
                installed_updater=updater, installed_root=installed, transaction_parent=work)
    return args, installed, work


def test_prepare_does_not_modify_installed_files(fixture):
    args, installed, work = fixture
    tx = prepare_signed_delivery_transaction(**args)
    assert (installed / 'resources/palette.json').read_text() == 'old'
    assert _read(tx)[1]['state'] == 'prepared'
    assert (tx / 'backup/resources/palette.json').read_text() == 'old'
    assert (tx / 'staged/resources/palette.json').read_text() == 'new'
    assert len(list(work.glob('delivery-delta-verify-*'))) == 0


def test_offline_apply_rollback(fixture):
    args, installed, _ = fixture
    tx = prepare_signed_delivery_transaction(**args)
    with pytest.raises(ValueError, match='onayı'):
        apply_transaction(tx, stopped=True, approved=False)
    apply_transaction(tx, stopped=True, approved=True)
    assert (installed / 'resources/palette.json').read_text() == 'new'
    rollback_transaction(tx, stopped=True)
    assert (installed / 'resources/palette.json').read_text() == 'old'


def test_rejects_modified_installed_old_file(fixture):
    args, installed, work = fixture
    (installed / 'resources/palette.json').write_text('tampered')
    with pytest.raises(ValueError, match='önceki'):
        prepare_signed_delivery_transaction(**args)
    assert not list(work.iterdir())


def test_rejects_bad_signature(fixture):
    args, _, work = fixture
    args['manifest_signature'] = b'0' * 64
    with pytest.raises(ValueError, match='imzası'):
        prepare_signed_delivery_transaction(**args)
    assert not list(work.iterdir())


def test_rejects_wrong_updater(fixture):
    args, installed, work = fixture
    (installed / 'Updater.exe').write_bytes(b'wrong')
    with pytest.raises(ValueError, match='güncelleyici'):
        prepare_signed_delivery_transaction(**args)
    assert not list(work.iterdir())


def test_rejects_wrong_installed_app_version_pair(fixture):
    args, _, work = fixture
    args['base_version'] = '1.0.2'
    with pytest.raises(ValueError, match='kimliği'):
        prepare_signed_delivery_transaction(**args)
    assert not list(work.iterdir())


def test_rejects_transaction_inside_install(fixture):
    args, installed, _ = fixture
    args['transaction_parent'] = installed
    with pytest.raises(ValueError, match='bağımsız'):
        prepare_signed_delivery_transaction(**args)


def test_rejects_tampered_delta_archive(fixture):
    args, _, _ = fixture
    args['archive'] = args['archive'] + b'bad'
    with pytest.raises(ValueError, match='ZIP özeti'):
        prepare_signed_delivery_transaction(**args)
