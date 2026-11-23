import json
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.exceptions import InvalidSignature
from update_manifest import manifest_bytes, verify
from common_updater_compatibility import required_assets
from common_release_layout import layout
from signing_manager import load_private, fingerprint


@pytest.fixture
def signed_manifest(tmp_path, registered_test_apps):
    key = Ed25519PrivateKey.generate()
    artifact, manifest, signature = [tmp_path / n for n in required_assets('rundows', '1.2.3')]
    artifact.write_bytes(b'installer test bytes')
    raw = manifest_bytes(artifact, 'rundows', '1.2.3')
    manifest.write_bytes(raw)
    signature.write_text(key.sign(raw).hex(), encoding='ascii')
    pub = tmp_path / 'trusted.pem'
    pub.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    return key, artifact, manifest, signature, pub


def test_hex_signature_is_accepted(signed_manifest):
    _, artifact, manifest, signature, pub = signed_manifest
    assert verify(artifact, manifest, signature, pub, 'rundows', '1.2.3')['name'] == artifact.name


@pytest.mark.parametrize('field,value', [('app', 'Mizansen'), ('tag', 'Mizansen-v1.2.3'), ('name', 'other.exe'),
                                        ('size', 999), ('sha256', 'a' * 64), ('version', '1.2.4')])
def test_even_valid_signature_cannot_hide_wrong_manifest_identity(signed_manifest, field, value):
    key, artifact, manifest, signature, pub = signed_manifest
    data = json.loads(manifest.read_bytes()); data[field] = value
    raw = json.dumps(data).encode()
    manifest.write_bytes(raw); signature.write_text(key.sign(raw).hex(), encoding='ascii')
    with pytest.raises(ValueError):
        verify(artifact, manifest, signature, pub, 'rundows', '1.2.3')


def test_changed_artifact_rejected_after_manifest_signed(signed_manifest):
    _, artifact, manifest, signature, pub = signed_manifest
    artifact.write_bytes(b'other bytes')
    with pytest.raises(ValueError):
        verify(artifact, manifest, signature, pub, 'rundows', '1.2.3')


def test_forged_signature_rejected(signed_manifest):
    _, artifact, manifest, signature, pub = signed_manifest
    signature.write_text('00' * 64, encoding='ascii')
    with pytest.raises(InvalidSignature):
        verify(artifact, manifest, signature, pub, 'rundows', '1.2.3')


def test_existing_hex_seed_read_without_rewriting(tmp_path):
    key = Ed25519PrivateKey.generate()
    raw = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
    path = tmp_path / 'synthetic.key'
    content = raw.hex() + '\n'
    path.write_text(content, encoding='ascii')
    assert fingerprint(load_private(path)) == fingerprint(key)
    assert path.read_text(encoding='ascii') == content


def test_playlist_contract_matches_reviewed_source(registered_test_apps):
    assert required_assets('playlist-studio', '4.3.4')[0] == 'PlaylistStudio-4.3.4-Setup-x64.exe'
    assert layout('playlist-studio', '4.3.4').tag == 'PlaylistStudio-v4.3.4'


@pytest.mark.parametrize('app,prefix', [('mediasist', 'MediAsist'), ('mizansen', 'Mizansen')])
def test_additional_reviewed_updaters(app, prefix):
    assert required_assets(app, '1.2.3')[1] == prefix + '-1.2.3-manifest.json'
