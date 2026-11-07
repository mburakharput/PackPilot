import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from signing_manager import enroll_key, inspect_key
from managed_full_draft_pipeline import preflight_signing


def test_matching_pinned_public_key(tmp_path):
    private=Ed25519PrivateKey.generate()
    key=tmp_path/'mizansen.key'
    key.write_bytes(private.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    trusted=tmp_path/'trusted.pem'
    trusted.write_bytes(private.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
    cfg=tmp_path/'keys.json'
    enroll_key(cfg,'mizansen',key,inspect_key(key)['fingerprint'])
    assert preflight_signing('mizansen',cfg,trusted)==inspect_key(key)['fingerprint']


def test_mismatched_trusted_key_blocked(tmp_path):
    private=Ed25519PrivateKey.generate()
    key=tmp_path/'mizansen.key'
    key.write_bytes(private.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    trusted=tmp_path/'trusted.pem'
    trusted.write_bytes(Ed25519PrivateKey.generate().public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo))
    cfg=tmp_path/'keys.json'
    enroll_key(cfg,'mizansen',key,inspect_key(key)['fingerprint'])
    with pytest.raises(ValueError,match='eşleşmiyor'):
        preflight_signing('mizansen',cfg,trusted)


def test_unknown_app_key_blocked(tmp_path):
    with pytest.raises(ValueError,match='tanıtılmamış'):
        preflight_signing('mizansen',tmp_path/'missing.json',tmp_path/'none.pem')
