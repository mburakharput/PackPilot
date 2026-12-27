import hashlib
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from signature_verify import VerificationError, verify_release_artifact


@pytest.fixture
def sample(tmp_path):
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    artifact = tmp_path / 'candidate.exe'
    artifact.write_bytes(b'candidate binary - not an actual installer')
    signature = tmp_path / 'candidate.sig'
    signature.write_bytes(key.sign(artifact.read_bytes()))
    pub = tmp_path / 'trusted.pem'
    pub.write_bytes(public)
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    return artifact, signature, pub, digest


def test_valid(sample):
    result = verify_release_artifact(*sample)
    assert result['verified'] is True


def test_modified_artifact_fails(sample):
    artifact, signature, pub, digest = sample
    artifact.write_bytes(b'tampered')
    with pytest.raises(VerificationError, match='SHA-256'):
        verify_release_artifact(artifact, signature, pub, digest)


def test_signature_from_other_key_fails(sample):
    artifact, signature, pub, digest = sample
    signature.write_bytes(Ed25519PrivateKey.generate().sign(artifact.read_bytes()))
    with pytest.raises(VerificationError, match='imzası geçersiz'):
        verify_release_artifact(artifact, signature, pub, digest)


def test_wrong_key_type_fails(sample):
    from cryptography.hazmat.primitives.asymmetric import rsa
    artifact, signature, pub, digest = sample
    pub.write_bytes(rsa.generate_private_key(public_exponent=65537, key_size=2048).public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    with pytest.raises(VerificationError, match='Ed25519 türünde değil'):
        verify_release_artifact(artifact, signature, pub, digest)


def test_truncated_signature_fails(sample):
    artifact, signature, pub, digest = sample
    signature.write_bytes(signature.read_bytes()[:10])
    with pytest.raises(VerificationError, match='64 bayt'):
        verify_release_artifact(artifact, signature, pub, digest)


def test_bad_digest_format_fails(sample):
    artifact, signature, pub, _ = sample
    with pytest.raises(VerificationError, match='biçimi'):
        verify_release_artifact(artifact, signature, pub, '1234')
