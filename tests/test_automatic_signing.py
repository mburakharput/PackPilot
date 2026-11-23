import json
import subprocess
import time
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import automatic_signing
from build_receipt import sha256
from receipt_store import store
from signing_manager import enroll_key, fingerprint, inspect_key, SigningError
from update_manifest import verify as verify_manifest
from signature_verify import verify_release_artifact
from workflow import execute


APP = 'rundows'
VERSION = '1.2.3'
REPOSITORY = 'mburakharput/uygulama-guncellemeleri'


@pytest.fixture(autouse=True)
def isolated_test_release_mapping(monkeypatch):
    """Give signing fixtures a deterministic public release target.

    The production matcher and signing guard still execute normally. Never
    depend on the developer machine's release-center.json in unit tests.
    """
    import release_center_profiles
    monkeypatch.setattr(release_center_profiles, 'configured_mapping', lambda path: {
        'schema': 1, 'default_public_repository': REPOSITORY, 'applications': {},
    })


def test_auto_sign_rejects_wrong_selected_release_repository(tmp_path, monkeypatch, registered_test_apps):
    key = Ed25519PrivateKey.generate()
    raw = key.public_key().public_bytes(serialization.Encoding.Raw,
                                        serialization.PublicFormat.Raw).hex()
    monkeypatch.setattr(automatic_signing, 'PINNED_UPDATE_PUBLIC_KEYS', {APP: raw})
    source, config, _, _, _ = _setup(tmp_path, trusted_key=key)
    import release_center_profiles
    monkeypatch.setattr(release_center_profiles, 'configured_mapping', lambda path: {
        'schema': 1, 'default_public_repository': 'different-owner/updates', 'applications': {},
    })
    with pytest.raises(SigningError, match='Updater release deposu kayıtlı yayın hedefiyle uyuşmuyor'):
        automatic_signing.verify_signing_readiness(APP, source, config)


def _store_verified_setup(artifact, app, version, display_name):
    """Real schema=2 candidate receipt, not the retired bundled-app schema=1."""
    data = {
        'schema': 2, 'artifact': artifact.name, 'sha256': sha256(artifact),
        'version': version,
        'delivery': {'format': 'setup', 'app_id': app, 'version': version,
                     'name': display_name, 'architecture': 'x64'},
    }
    return store(artifact, data)


def _pem(public_key):
    return public_key.public_bytes(serialization.Encoding.PEM,
                                   serialization.PublicFormat.SubjectPublicKeyInfo)


def _setup(tmp_path, *, enrolled_key=None, trusted_key=None):
    source = tmp_path / 'source'
    source.mkdir()
    trusted_key = trusted_key or Ed25519PrivateKey.generate()
    release = {'version': VERSION, 'repository': REPOSITORY, 'asset_prefix': 'RunDows',
               'tag_prefix': 'RunDows-v', 'signing_public_key': trusted_key.public_key()
               .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()}
    (source / 'release-config.json').write_text(json.dumps(release), encoding='utf-8')
    signing_key = enrolled_key or trusted_key
    key_path = tmp_path / 'temporary-test-private.key'
    raw_seed = signing_key.private_bytes(serialization.Encoding.Raw,
                                         serialization.PrivateFormat.Raw,
                                         serialization.NoEncryption())
    key_path.write_text(raw_seed.hex(), encoding='ascii')
    config = tmp_path / 'signing-test.json'
    enroll_key(config, APP, key_path, inspect_key(key_path)['fingerprint'])
    artifact_dir = tmp_path / 'output'
    artifact_dir.mkdir()
    artifact = artifact_dir / 'RunDows-1.2.3-Setup-x64.exe'
    pe = bytearray(256)
    pe[:2] = b'MZ'
    pe[60:64] = (128).to_bytes(4, 'little')
    pe[128:132] = b'PE\x00\x00'
    artifact.write_bytes(pe)
    _store_verified_setup(artifact, APP, VERSION, 'RunDows')
    return source, config, artifact_dir, artifact, trusted_key


def test_auto_sign_uses_enrolled_key_matching_pinned_updater_and_verifies_manifest(tmp_path, monkeypatch, registered_test_apps):
    key = Ed25519PrivateKey.generate()
    public_raw = key.public_key().public_bytes(serialization.Encoding.Raw,
                                               serialization.PublicFormat.Raw).hex()
    monkeypatch.setattr(automatic_signing, 'PINNED_UPDATE_PUBLIC_KEYS', {APP: public_raw})
    source, config, output, artifact, _ = _setup(tmp_path, trusted_key=key)
    evidence = automatic_signing.sign_candidate(
        APP, source, output, config, started_at=time.time() - 10,
        source_commit='a' * 40)
    trusted = tmp_path / 'trusted-test-public.pem'
    readiness = automatic_signing.verify_signing_readiness(APP, source, config)
    trusted.write_bytes(readiness['trusted_public_pem'])
    manifest_path = artifact.with_name('RunDows-1.2.3-manifest.json')
    signature_path = manifest_path.with_name(manifest_path.name + '.sig')
    verified = verify_manifest(artifact, manifest_path, signature_path,
                               trusted, APP, VERSION)
    assert verified['sha256'] == evidence['artifact_sha256']
    assert evidence['package_signature_verified']
    assert evidence['manifest_signature_verified']
    assert evidence['signed_receipt_signature_verified']
    assert not evidence['published']
    assert evidence['trusted_key_fingerprint'] == fingerprint(key)


def test_auto_sign_rejects_enrolled_key_from_another_app_key(tmp_path, monkeypatch, registered_test_apps):
    trusted = Ed25519PrivateKey.generate()
    wrong = Ed25519PrivateKey.generate()
    trusted_raw = trusted.public_key().public_bytes(serialization.Encoding.Raw,
                                                    serialization.PublicFormat.Raw).hex()
    monkeypatch.setattr(automatic_signing, 'PINNED_UPDATE_PUBLIC_KEYS', {APP: trusted_raw})
    source, config, output, artifact, _ = _setup(tmp_path, enrolled_key=wrong, trusted_key=trusted)
    with pytest.raises(SigningError, match='güvenilir updater anahtarıyla uyuşmuyor'):
        automatic_signing.sign_candidate(APP, source, output, config, started_at=time.time() - 10)
    assert not artifact.with_name(artifact.name + '.sig').exists()


def test_auto_sign_rejects_unenrolled_or_missing_private_key(tmp_path, monkeypatch, registered_test_apps):
    key = Ed25519PrivateKey.generate()
    raw = key.public_key().public_bytes(serialization.Encoding.Raw,
                                        serialization.PublicFormat.Raw).hex()
    monkeypatch.setattr(automatic_signing, 'PINNED_UPDATE_PUBLIC_KEYS', {APP: raw})
    source, config, _, _, _ = _setup(tmp_path, trusted_key=key)
    config.unlink()
    with pytest.raises(SigningError, match='yeni anahtar oluşturulmadı'):
        automatic_signing.verify_signing_readiness(APP, source, config)


def test_auto_sign_rejects_changed_updater_key_and_unsupported_teacher(tmp_path, monkeypatch, registered_test_apps):
    trusted = Ed25519PrivateKey.generate()
    wrong = Ed25519PrivateKey.generate()
    trusted_raw = trusted.public_key().public_bytes(serialization.Encoding.Raw,
                                                    serialization.PublicFormat.Raw).hex()
    monkeypatch.setattr(automatic_signing, 'PINNED_UPDATE_PUBLIC_KEYS', {APP: trusted_raw})
    source, config, _, _, _ = _setup(tmp_path, trusted_key=wrong)
    with pytest.raises(SigningError, match='sabit güven profiliyle uyuşmuyor'):
        automatic_signing.verify_signing_readiness(APP, source, config)
    with pytest.raises(SigningError, match='sözleşmesi doğrulanmadı'):
        automatic_signing.verify_signing_readiness('ogretmen-asistani', source, config)


def test_mediassist_uses_its_pinned_contract_but_requires_its_existing_enrollment(tmp_path):
    source = tmp_path / 'mediassist'
    source.mkdir()
    (source / 'release-config.json').write_text(json.dumps({
        'version': '2026.10.28.1', 'repository': REPOSITORY,
        'asset_prefix': 'MediAsist', 'tag_prefix': 'MediAsist-v',
        'signing_public_key': automatic_signing.PINNED_UPDATE_PUBLIC_KEYS['mediasist']}), encoding='utf-8')
    config = tmp_path / 'no-mediassist-key.json'
    with pytest.raises(SigningError, match='anahtarı kayıtlı değil'):
        automatic_signing.verify_signing_readiness('mediasist', source, config)


def test_mediassist_uses_its_existing_asset_prefix_tag_and_manifest_contract(tmp_path, monkeypatch, registered_test_apps):
    app = 'mediasist'
    version = '2026.10.28.1'
    release_repo = 'mburakharput/uygulama-guncellemeleri'
    key = Ed25519PrivateKey.generate()
    public_raw = key.public_key().public_bytes(serialization.Encoding.Raw,
                                               serialization.PublicFormat.Raw).hex()
    monkeypatch.setattr(automatic_signing, 'PINNED_UPDATE_PUBLIC_KEYS', {app: public_raw})
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'release-config.json').write_text(json.dumps({
        'version': version, 'repository': release_repo,
        'asset_prefix': 'MediAsist', 'tag_prefix': 'MediAsist-v',
        'signing_public_key': public_raw}), encoding='utf-8')
    key_path = tmp_path / 'mediassist-test-private.key'
    key_path.write_text(key.private_bytes(serialization.Encoding.Raw,
                                          serialization.PrivateFormat.Raw,
                                          serialization.NoEncryption()).hex(), encoding='ascii')
    config = tmp_path / 'mediassist-test-signing.json'
    enroll_key(config, app, key_path, inspect_key(key_path)['fingerprint'])
    output = tmp_path / 'mediassist-output'
    output.mkdir()
    artifact = output / f'MediAsist-{version}-Setup-x64.exe'
    pe = bytearray(256)
    pe[:2] = b'MZ'
    pe[60:64] = (128).to_bytes(4, 'little')
    pe[128:132] = b'PE\x00\x00'
    artifact.write_bytes(pe)
    _store_verified_setup(artifact, app, version, 'MediAsist')
    evidence = automatic_signing.sign_candidate(app, source, output, config,
                                                started_at=time.time() - 10)
    manifest = output / f'MediAsist-{version}-manifest.json'
    signature = output / (manifest.name + '.sig')
    trusted = tmp_path / 'mediassist-trusted-test.pem'
    trusted.write_bytes(_pem(key.public_key()))
    verified = verify_manifest(artifact, manifest, signature, trusted, app, version)
    assert verified['tag'] == 'MediAsist-v' + version
    assert verified['app'] == 'MediAsist'
    assert evidence['manifest_signature_verified'] is True


def test_auto_sign_rejects_stale_candidate_and_mismatched_sha(tmp_path, monkeypatch, registered_test_apps):
    key = Ed25519PrivateKey.generate()
    raw = key.public_key().public_bytes(serialization.Encoding.Raw,
                                        serialization.PublicFormat.Raw).hex()
    monkeypatch.setattr(automatic_signing, 'PINNED_UPDATE_PUBLIC_KEYS', {APP: raw})
    source, config, output, artifact, _ = _setup(tmp_path, trusted_key=key)
    with pytest.raises(SigningError, match='Tek ve yeni doğrulanmış'):
        automatic_signing.sign_candidate(APP, source, output, config, started_at=time.time() + 10)
    artifact.write_bytes(b'changed after receipt')
    with pytest.raises(SigningError, match='Tek ve yeni doğrulanmış'):
        automatic_signing.sign_candidate(APP, source, output, config, started_at=time.time() - 10)


def test_teacher_signing_is_explicitly_unsupported():
    assert automatic_signing.signing_support('ogretmen-asistani') is False


def test_registered_app_cannot_use_retired_shared_workflow(tmp_path, registered_test_apps):
    """The obsolete direct builder must not bypass the schema=2 evidence gate."""
    calls = []
    with pytest.raises(ValueError, match='Bilinmeyen uygulama|kayıtlı|genel|doğrulanmış test paketi'):
        execute(APP, tmp_path / 'source', package=True, output=tmp_path / 'output',
                local_source=tmp_path, local_entrypoint=tmp_path / 'main.py',
                runner=lambda *args, **kwargs: calls.append(args), sign_update=False)
    assert calls == []
    assert not (tmp_path / 'output').exists()


def test_registered_signing_never_creates_missing_schema2_receipt(tmp_path, registered_test_apps):
    from common_artifact_receipt import create as create_receipt
    source, config, output, artifact, _ = _setup(tmp_path)
    artifact.with_name(artifact.name + '.receipt.json').unlink()
    with pytest.raises(ValueError, match='schema=2'):
        create_receipt(artifact, APP, VERSION)


def test_registered_signing_rejects_schema2_receipt_with_wrong_identity(tmp_path, registered_test_apps):
    from common_artifact_receipt import create as create_receipt
    source, config, output, artifact, _ = _setup(tmp_path)
    sidecar = artifact.with_name(artifact.name + '.receipt.json')
    stored = json.loads(sidecar.read_text(encoding='utf-8'))
    stored['delivery']['app_id'] = 'mediasist'
    sidecar.write_text(json.dumps(stored), encoding='utf-8')
    with pytest.raises(ValueError, match='uyuşmuyor'):
        create_receipt(artifact, APP, VERSION)
