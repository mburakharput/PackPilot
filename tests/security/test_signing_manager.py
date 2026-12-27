import json
import pytest
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from signing_manager import inspect_key, enroll_key, sign_artifact, SigningError, key_status


def setup(tmp_path):
    key = Ed25519PrivateKey.generate()
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    path = tmp_path / 'release.key'
    path.write_bytes(pem)
    return path, tmp_path/'settings.json', tmp_path/'program.zip'


def test_enroll_sign_verify(tmp_path):
    from signature_verify import verify_release_artifact
    path, config, artifact = setup(tmp_path)
    info = inspect_key(path)
    assert 'PRIVATE KEY' not in str(info)
    enroll_key(config, 'rundows', path, info['fingerprint'])
    assert 'PRIVATE KEY' not in config.read_text()
    artifact.write_bytes(b'candidate')
    result = sign_artifact(config, 'rundows', artifact)
    pub = tmp_path/'trusted.pem'
    pub.write_bytes(info['public_pem'])
    assert verify_release_artifact(artifact, result['signature'], pub, result['sha256'])['verified']
    assert result['status'] == 'LOCAL_SIGNED_NOT_PUBLISHED'


def test_enrollment_requires_confirmation(tmp_path):
    key, cfg, _ = setup(tmp_path)
    with pytest.raises(SigningError, match='uyuşmuyor'):
        enroll_key(cfg, 'rundows', key, '0'*64)
    assert not cfg.exists()


def test_no_key_fails(tmp_path):
    _, cfg, artifact = setup(tmp_path)
    artifact.write_bytes(b'file')
    with pytest.raises(SigningError, match='tanıtın'):
        sign_artifact(cfg, 'rundows', artifact)


def test_key_replacement_detected(tmp_path):
    key, cfg, artifact = setup(tmp_path)
    enroll_key(cfg, 'rundows', key, inspect_key(key)['fingerprint'])
    another = Ed25519PrivateKey.generate()
    key.write_bytes(another.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    artifact.write_bytes(b'file')
    with pytest.raises(SigningError, match='değişmiş'):
        sign_artifact(cfg, 'rundows', artifact)
    assert not (tmp_path/'program.zip.sig').exists()


def test_reject_wrong_algorithm(tmp_path):
    from cryptography.hazmat.primitives.asymmetric import rsa
    key, _, _ = setup(tmp_path)
    k = rsa.generate_private_key(public_exponent=65537,key_size=2048)
    key.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    with pytest.raises(SigningError, match='Ed25519'):
        inspect_key(key)


def test_different_apps(tmp_path):
    key, cfg, _ = setup(tmp_path)
    enroll_key(cfg, 'izrota', key, inspect_key(key)['fingerprint'])
    assert key_status(cfg, 'rundows') is None
    assert key_status(cfg, 'izrota') is not None
