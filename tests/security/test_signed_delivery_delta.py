import hashlib
import json
import zipfile

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from delivery_delta_builder import build_signed_delivery_delta, verify_signed_delivery_delta


@pytest.fixture
def ctx(tmp_path):
    old, new, out = (tmp_path / part for part in ('old', 'new', 'out'))
    out.mkdir()
    for root, value in ((old, 'before'), (new, 'after')):
        (root / 'resources').mkdir(parents=True)
        (root / 'resources' / 'ui.json').write_text(value)
        (root / 'demo.exe').write_bytes(b'unmodified executable')
    updater = tmp_path / 'updater.exe'
    updater.write_bytes(b'installed helper fixture')
    key = Ed25519PrivateKey.generate()
    priv, pub = tmp_path / 'key.pem', tmp_path / 'pub.pem'
    priv.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    pub.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    data = {'schema': 1, 'app_id': 'org.demo.app', 'base_version': '1.0.0',
            'target_version': '1.0.1', 'file_scope': ['resources'],
            'updater': 'installed-transactional-v1', 'updater_sha256': hashlib.sha256(updater.read_bytes()).hexdigest()}
    raw = json.dumps(data, sort_keys=True).encode()
    args = dict(app_id='org.demo.app', base_version='1.0.0', target_version='1.0.1',
                old_root=old, new_root=new, installed_updater=updater,
                capability_raw=raw, capability_signature=key.sign(raw),
                pinned_public_key=pub, signing_private_key=priv, output_dir=out)
    return args


def test_build_three_signed_artifacts_and_verify(ctx):
    paths = build_signed_delivery_delta(**ctx)
    assert all(p.exists() for p in paths)
    with zipfile.ZipFile(paths[0]) as zf:
        assert zf.namelist() == ['resources/ui.json']
    doc = verify_signed_delivery_delta(paths[0].read_bytes(), paths[1].read_bytes(),
                                       paths[2].read_bytes(), ctx['pinned_public_key'],
                                       app_id='org.demo.app',base_version='1.0.0',
                                       target_version='1.0.1',installed_updater=ctx['installed_updater'])
    assert doc['schema'] == 2 and doc['files'][0]['size'] == 5


def test_no_overwrite(ctx):
    build_signed_delivery_delta(**ctx)
    with pytest.raises(ValueError, match='zaten var'):
        build_signed_delivery_delta(**ctx)


def test_exe_change_does_not_create_partial_delta(ctx):
    (ctx['new_root'] / 'demo.exe').write_bytes(b'changed')
    with pytest.raises(ValueError, match='tam Setup'):
        build_signed_delivery_delta(**ctx)
    assert not list(ctx['output_dir'].iterdir())


def test_private_key_must_match_pinned_public(ctx, tmp_path):
    other = Ed25519PrivateKey.generate()
    ctx['signing_private_key'].write_bytes(other.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    with pytest.raises(ValueError, match='eşleşmiyor'):
        build_signed_delivery_delta(**ctx)
    assert not list(ctx['output_dir'].iterdir())


def test_corrupted_bundle_signature_rejected(ctx):
    paths = build_signed_delivery_delta(**ctx)
    with pytest.raises(ValueError, match='imzası'):
        verify_signed_delivery_delta(paths[0].read_bytes(),paths[1].read_bytes(), b'0'*64,
                                     ctx['pinned_public_key'],app_id='org.demo.app',
                                     base_version='1.0.0',target_version='1.0.1',installed_updater=ctx['installed_updater'])


def test_corrupt_bundle_zip_rejected(ctx):
    paths = build_signed_delivery_delta(**ctx)
    with pytest.raises(ValueError, match='ZIP özeti'):
        verify_signed_delivery_delta(b'invalid', paths[1].read_bytes(),paths[2].read_bytes(),
                                     ctx['pinned_public_key'],app_id='org.demo.app',
                                     base_version='1.0.0',target_version='1.0.1',installed_updater=ctx['installed_updater'])
