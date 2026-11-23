"""r328: signed-key discovery in nested directories with fail-closed ambiguity."""
import json
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from signing_key_directory import find_matching_key
from signing_manager import SigningError, fingerprint


def make_key(path):
    key = Ed25519PrivateKey.generate()
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return fingerprint(key)


def registry(root):
    conf = root.parent / 'settings.json'
    conf.write_text(json.dumps({'keys': {}, 'key_directory': str(root)}), encoding='utf-8')
    return conf


def test_nested_private_key_found_and_public_key_ignored(tmp_path):
    root = tmp_path/'İmza Anahtarları'; private = root/'Özel Anahtar'; public = root/'Açık Anahtar'
    private.mkdir(parents=True); public.mkdir()
    pin = make_key(private/'release.key')
    (public/'release.pub.pem').write_text('not a private key')
    assert find_matching_key(registry(root), 'my-app', pin) == str(private/'release.key')


def test_deep_nested_key_is_discovered(tmp_path):
    root=tmp_path/'keys'; root.mkdir()
    nested=root/'one'/'two'/'three'; nested.mkdir(parents=True)
    pin=make_key(nested/'release.pem')
    assert find_matching_key(registry(root), 'my-app', pin) == str(nested/'release.pem')


def test_duplicate_key_across_subfolders_requires_manual_selection(tmp_path):
    root=tmp_path/'keys'; one=root/'one'; two=root/'two'
    one.mkdir(parents=True); two.mkdir()
    pin=make_key(one/'release.key')
    (two/'duplicate.hex').write_bytes((one/'release.key').read_bytes())
    with pytest.raises(SigningError, match='birden fazla'):
        find_matching_key(registry(root), 'my-app', pin)


def test_symlink_directory_never_traversed(tmp_path):
    root=tmp_path/'keys'; root.mkdir()
    external=tmp_path/'external'; external.mkdir()
    pin=make_key(external/'release.key')
    (root/'link').symlink_to(external, target_is_directory=True)
    assert find_matching_key(registry(root), 'my-app', pin) is None


def test_missing_key_returns_none(tmp_path):
    root=tmp_path/'keys'; (root/'Özel Anahtar').mkdir(parents=True)
    assert find_matching_key(registry(root), 'my-app', '0'*64) is None


def test_excessive_tree_is_not_treated_as_missing_key(tmp_path):
    root=tmp_path/'keys'; root.mkdir()
    folder=root
    for i in range(13):
        folder=folder/f'd{i}'; folder.mkdir()
    with pytest.raises(SigningError, match='çok derin'):
        find_matching_key(registry(root), 'my-app', '0'*64)
