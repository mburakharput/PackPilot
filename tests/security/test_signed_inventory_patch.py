import json
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from packpilot_file_inventory import create_inventory, sign_inventory
from signed_inventory_patch_plan import build_from_signed_baseline
from self_binary_patch_bundle import verify_binary_patch_candidate


def scenario(tmp_path):
    old, new, out = (tmp_path / p for p in ('old', 'new', 'output'))
    for folder in (old, new, out): folder.mkdir()
    (old / 'PackPilot.exe').write_bytes(b'MZ-OLD')
    (new / 'PackPilot.exe').write_bytes(b'MZ-NEW')
    (old / 'lib.dll').write_bytes(b'unchanged')
    (new / 'lib.dll').write_bytes(b'unchanged')
    setup = tmp_path / 'PackPilot-1.3.24-64bit.exe'
    setup.write_bytes(b'dummy old Setup')
    signer = Ed25519PrivateKey.generate()
    key = tmp_path / 'private.pem'; pub = tmp_path / 'trusted.pem'
    key.write_bytes(signer.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    pub.write_bytes(signer.public_key().public_bytes(serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo))
    manifest = tmp_path / 'PackPilot-1.3.24-files.json'
    signature = tmp_path / 'PackPilot-1.3.24-files.json.sig'
    raw = create_inventory(old, setup, '1.3.24')
    manifest.write_bytes(raw)
    # sign_inventory can accept PEM private keys as well as raw hex keys.
    signature.write_text(sign_inventory(raw, key, pub), encoding='ascii')
    args = dict(baseline_manifest=manifest, baseline_signature=signature,
                baseline_setup=setup, base_version='1.3.24', new_root=new,
                target_version='1.3.25', signing_private_key=key,
                pinned_public_key=pub, output_dir=out)
    return args, old, new


def test_candidate_uses_signed_old_hashes_without_old_snapshot(tmp_path):
    args, old, new = scenario(tmp_path)
    paths = build_from_signed_baseline(**args)
    doc = json.loads(paths[1].read_bytes())
    assert [r['path'] for r in doc['files']] == ['PackPilot.exe']
    assert doc['installation_enabled'] is False and doc['publication_authorized'] is False
    assert verify_binary_patch_candidate(archive=paths[0].read_bytes(), manifest=paths[1].read_bytes(),
        signature=paths[2].read_bytes(), pinned_public_key=args['pinned_public_key'],
        old_inventory={r['path']: {'sha256': r['sha256'], 'size': r['size']}
                       for r in json.loads(args['baseline_manifest'].read_bytes())['files']})['installation_enabled'] is False
    # Old installed source is not necessary to create the patch: this is the key r397 property.
    for p in old.iterdir(): p.unlink()
    old.rmdir()
    assert paths[0].is_file()


def test_modified_setup_rejected(tmp_path):
    args, *_ = scenario(tmp_path)
    args['baseline_setup'].write_bytes(b'changed Setup')
    with pytest.raises(Exception): build_from_signed_baseline(**args)


def test_invalid_old_signature_rejected(tmp_path):
    args, *_ = scenario(tmp_path)
    args['baseline_signature'].write_text('00' * 64)
    with pytest.raises(Exception): build_from_signed_baseline(**args)


def test_modified_old_manifest_rejected(tmp_path):
    args, *_ = scenario(tmp_path)
    doc = json.loads(args['baseline_manifest'].read_bytes())
    doc['files'][0]['sha256'] = '0' * 64
    args['baseline_manifest'].write_text(json.dumps(doc))
    with pytest.raises(Exception): build_from_signed_baseline(**args)


def test_adding_or_deleting_file_falls_back_to_setup(tmp_path):
    args, *_ = scenario(tmp_path)
    (args['new_root'] / 'added.pyd').write_bytes(b'new')
    with pytest.raises(ValueError, match='tam Setup'): build_from_signed_baseline(**args)


def test_protected_updater_blocked(tmp_path):
    args, old, new = scenario(tmp_path)
    (old / 'PackPilot-Updater.exe').write_bytes(b'old')
    (new / 'PackPilot-Updater.exe').write_bytes(b'new')
    raw = create_inventory(old, args['baseline_setup'], '1.3.24')
    args['baseline_manifest'].write_bytes(raw)
    args['baseline_signature'].write_text(sign_inventory(raw, args['signing_private_key'], args['pinned_public_key']))
    with pytest.raises(ValueError, match='Korunan'): build_from_signed_baseline(**args)


def test_different_signer_rejected(tmp_path):
    args, *_ = scenario(tmp_path)
    other = Ed25519PrivateKey.generate()
    args['signing_private_key'].write_bytes(other.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    with pytest.raises(Exception): build_from_signed_baseline(**args)


def test_no_overwrite(tmp_path):
    args, *_ = scenario(tmp_path)
    build_from_signed_baseline(**args)
    with pytest.raises(ValueError, match='üzerine'): build_from_signed_baseline(**args)


def test_no_change_rejected(tmp_path):
    args, old, new = scenario(tmp_path)
    (new / 'PackPilot.exe').write_bytes((old / 'PackPilot.exe').read_bytes())
    with pytest.raises(ValueError, match='Değişiklik yok'): build_from_signed_baseline(**args)
