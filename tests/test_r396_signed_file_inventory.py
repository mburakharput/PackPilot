import json
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from packpilot_file_inventory import create_inventory, sign_inventory, verify_inventory, sidecar_names


def case(tmp_path):
    root = tmp_path / 'frozen'; root.mkdir()
    (root / 'PackPilot.exe').write_bytes(b'v1 exe')
    (root / 'resources').mkdir()
    (root / 'resources' / 'style.qss').write_text('hi', encoding='utf-8')
    setup = tmp_path / 'PackPilot-1.3.25-64bit.exe'; setup.write_bytes(b'test Inno setup')
    private = Ed25519PrivateKey.generate()
    seed = private.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                  serialization.NoEncryption())
    seed_path = tmp_path / 'private.key'; seed_path.write_text(seed.hex(), encoding='ascii')
    pub_path = tmp_path / 'trusted.pub'
    pub_path.write_bytes(private.public_key().public_bytes(serialization.Encoding.PEM,
                                                            serialization.PublicFormat.SubjectPublicKeyInfo))
    raw = create_inventory(root, setup, '1.3.25')
    signature = sign_inventory(raw, seed_path, pub_path)
    return root, setup, raw, signature, seed_path, pub_path


def test_deterministic_signed_inventory(tmp_path):
    root, setup, raw, signature, _, pub = case(tmp_path)
    assert raw == create_inventory(root, setup, '1.3.25')
    result = verify_inventory(raw, signature, pub, setup, '1.3.25', snapshot=root)
    assert result['signature_verified'] and result['snapshot_verified']
    assert not result['install_authorized'] and not result['publish_authorized']
    assert len(result['files']) == 2
    assert sidecar_names('1.3.25') == ('PackPilot-1.3.25-files.json', 'PackPilot-1.3.25-files.json.sig')


def test_changed_setup_rejected(tmp_path):
    root, setup, raw, signature, _, pub = case(tmp_path)
    setup.write_bytes(b'changed')
    with pytest.raises(ValueError):
        verify_inventory(raw, signature, pub, setup, '1.3.25')


def test_changed_file_rejected_if_snapshot_supplied(tmp_path):
    root, setup, raw, signature, _, pub = case(tmp_path)
    (root/'PackPilot.exe').write_bytes(b'other exe')
    with pytest.raises(ValueError):
        verify_inventory(raw, signature, pub, setup, '1.3.25', snapshot=root)


def test_signature_tampering_rejected(tmp_path):
    _, setup, raw, signature, _, pub = case(tmp_path)
    with pytest.raises(Exception):
        verify_inventory(raw, '00'*64, pub, setup, '1.3.25')


def test_signer_must_match_existing_pinned_key(tmp_path):
    _, setup, raw, signature, key, pub = case(tmp_path)
    new = Ed25519PrivateKey.generate()
    other = tmp_path/'other.pub'
    other.write_bytes(new.public_key().public_bytes(serialization.Encoding.PEM,
                                                      serialization.PublicFormat.SubjectPublicKeyInfo))
    with pytest.raises(ValueError):
        sign_inventory(raw, key, other)


def test_wrong_version_rejected(tmp_path):
    _, setup, raw, signature, _, pub = case(tmp_path)
    with pytest.raises(ValueError):
        verify_inventory(raw, signature, pub, setup, '1.3.26')


def test_modified_json_rejected_even_if_re_signed(tmp_path):
    _, setup, raw, signature, key, pub = case(tmp_path)
    doc = json.loads(raw)
    doc['files'].append(dict(doc['files'][0]))
    mutated = (json.dumps(doc,sort_keys=True,indent=2)+'\n').encode()
    with pytest.raises(ValueError):
        sign_inventory(mutated, key, pub)


def test_symlinked_snapshot_rejected(tmp_path):
    root, setup, *_ = case(tmp_path)
    (root/'pointer.dll').symlink_to(root/'PackPilot.exe')
    with pytest.raises(ValueError):
        create_inventory(root, setup, '1.3.25')
