import json
import subprocess
import time
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import automatic_signing
from build_receipt import receipt
from receipt_store import store
from signing_manager import enroll_key, fingerprint, inspect_key, SigningError
from update_manifest import verify as verify_manifest
from signature_verify import verify_release_artifact
from workflow import execute


APP = 'rundows'
VERSION = '1.2.3'
REPOSITORY = 'mburakharput/uygulama-guncellemeleri'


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
    store(artifact, receipt(artifact, APP, VERSION, kind='windows'))
    return source, config, artifact_dir, artifact, trusted_key


def test_auto_sign_uses_enrolled_key_matching_pinned_updater_and_verifies_manifest(tmp_path, monkeypatch):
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


def test_auto_sign_rejects_enrolled_key_from_another_app_key(tmp_path, monkeypatch):
    trusted = Ed25519PrivateKey.generate()
    wrong = Ed25519PrivateKey.generate()
    trusted_raw = trusted.public_key().public_bytes(serialization.Encoding.Raw,
                                                    serialization.PublicFormat.Raw).hex()
    monkeypatch.setattr(automatic_signing, 'PINNED_UPDATE_PUBLIC_KEYS', {APP: trusted_raw})
    source, config, output, artifact, _ = _setup(tmp_path, enrolled_key=wrong, trusted_key=trusted)
    with pytest.raises(SigningError, match='güvenilir updater anahtarıyla uyuşmuyor'):
        automatic_signing.sign_candidate(APP, source, output, config, started_at=time.time() - 10)
    assert not artifact.with_name(artifact.name + '.sig').exists()


def test_auto_sign_rejects_unenrolled_or_missing_private_key(tmp_path, monkeypatch):
    key = Ed25519PrivateKey.generate()
    raw = key.public_key().public_bytes(serialization.Encoding.Raw,
                                        serialization.PublicFormat.Raw).hex()
    monkeypatch.setattr(automatic_signing, 'PINNED_UPDATE_PUBLIC_KEYS', {APP: raw})
    source, config, _, _, _ = _setup(tmp_path, trusted_key=key)
    config.unlink()
    with pytest.raises(SigningError, match='yeni anahtar oluşturulmadı'):
        automatic_signing.verify_signing_readiness(APP, source, config)


def test_auto_sign_rejects_changed_updater_key_and_unsupported_teacher(tmp_path, monkeypatch):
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


def test_mediassist_uses_its_existing_asset_prefix_tag_and_manifest_contract(tmp_path, monkeypatch):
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
    store(artifact, receipt(artifact, app, version, kind='windows'))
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


def test_auto_sign_rejects_stale_candidate_and_mismatched_sha(tmp_path, monkeypatch):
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


def test_shared_workflow_signs_only_after_fresh_windows_candidate_verification(tmp_path, monkeypatch):
    key = Ed25519PrivateKey.generate()
    public_raw = key.public_key().public_bytes(serialization.Encoding.Raw,
                                               serialization.PublicFormat.Raw).hex()
    monkeypatch.setattr(automatic_signing, 'PINNED_UPDATE_PUBLIC_KEYS', {APP: public_raw})
    source = tmp_path / 'rundows-source'
    (source / 'installer').mkdir(parents=True)
    (source / 'tests').mkdir()
    (source / 'main.py').write_text("APP_VERSION = '1.2.3'\n", encoding='utf-8')
    (source / 'tests' / 'test_example.py').write_text('def test_example(): assert True\n', encoding='utf-8')
    (source / 'requirements.txt').write_text('pytest\n', encoding='utf-8')
    (source / 'Windows_Kurulum_Olustur.ps1').write_text('build', encoding='utf-8')
    (source / 'installer' / 'rundows.iss').write_text(
        '#define AppVersion "1.2.3"\n[Setup]\nAppName=RunDows', encoding='utf-8')
    (source / 'release-config.json').write_text(json.dumps({
        'version': VERSION, 'repository': REPOSITORY, 'asset_prefix': 'RunDows',
        'tag_prefix': 'RunDows-v', 'signing_public_key': public_raw}), encoding='utf-8')
    key_path = tmp_path / 'test-private.key'
    seed = key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                             serialization.NoEncryption())
    key_path.write_text(seed.hex(), encoding='ascii')
    config = tmp_path / 'test-signing-config.json'
    enroll_key(config, APP, key_path, inspect_key(key_path)['fingerprint'])
    output = tmp_path / 'managed-output'
    calls = []
    messages = []

    def runner(command, **kwargs):
        calls.append(command)
        script = Path(command[1]).name
        if script == 'local_source_prepare.py':
            env = dict(kwargs.get('env') or {})
            env.update(PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
            return subprocess.run(command, **{**kwargs, 'env': env})
        if script in {'paketleyici.py', 'profile_test_cli.py'}:
            return subprocess.CompletedProcess(command, 0, 'Preflight OK', '')
        if script == 'playlist_standard_build.py':
            copied_source = Path(command[command.index('--source') + 1])
            artifact = copied_source / 'output' / 'RunDows-1.2.3-Setup-x64.exe'
            artifact.parent.mkdir(parents=True, exist_ok=True)
            pe = bytearray(256)
            pe[:2] = b'MZ'
            pe[60:64] = (128).to_bytes(4, 'little')
            pe[128:132] = b'PE\x00\x00'
            artifact.write_bytes(pe)
            return subprocess.CompletedProcess(command, 0, 'Build OK', '')
        raise AssertionError('Unexpected workflow step: ' + script)

    result = execute(APP, tmp_path / 'managed-source' / APP, package=True, output=output,
                     runner=runner, emit=messages.append, local_source=source,
                     local_entrypoint=source / 'main.py', sign_update=True,
                     signing_config=config)
    assert result == 0
    assert [Path(command[1]).name for command in calls] == [
        'local_source_prepare.py', 'paketleyici.py', 'profile_test_cli.py', 'playlist_standard_build.py']
    signing_stage = next(i for i, line in enumerate(messages)
                         if line.startswith('[5] Kurulum dosyası imzalanıyor'))
    assert any(line.startswith('AUTO_SIGNING_EVIDENCE=') for line in messages[signing_stage + 1:])
    evidence = json.loads(next(line.split('=', 1)[1] for line in messages
                               if line.startswith('AUTO_SIGNING_EVIDENCE=')))
    assert evidence['status'] == 'verified'
    assert evidence['manifest_signature_verified']
    assert evidence['published'] is False
    signing_events = [line for line in messages if line.startswith('SIGNING_STAGE=')]
    assert signing_events[0] == 'SIGNING_STAGE=key-check'
    assert signing_events[1].startswith('SIGNING_STAGE=key-verified:')
    assert signing_events[2:] == ['SIGNING_STAGE=signing', 'SIGNING_STAGE=integrity-check',
                                  'SIGNING_STAGE=verified']
    assert (output / 'RunDows-1.2.3-manifest.json').is_file()
    assert (output / 'RunDows-1.2.3-manifest.json.sig').is_file()
    assert not any('publish' in ' '.join(command).casefold() for command in calls)


def test_local_run_through_shared_workflow_signs_and_verifies_without_publishing(tmp_path, monkeypatch):
    key = Ed25519PrivateKey.generate()
    public_raw = key.public_key().public_bytes(serialization.Encoding.Raw,
                                               serialization.PublicFormat.Raw).hex()
    monkeypatch.setattr(automatic_signing, 'PINNED_UPDATE_PUBLIC_KEYS', {APP: public_raw})
    source = tmp_path / 'rundows-source'
    (source / 'installer').mkdir(parents=True)
    (source / 'tests').mkdir()
    entry = source / 'main.py'
    entry.write_text("APP_VERSION = '1.2.3'\n", encoding='utf-8')
    (source / 'tests' / 'test_sample.py').write_text('def test_sample(): assert True\n', encoding='utf-8')
    (source / 'requirements.txt').write_text('pytest\n', encoding='utf-8')
    (source / 'release-config.json').write_text(json.dumps({
        'version': VERSION, 'repository': REPOSITORY, 'asset_prefix': 'RunDows',
        'tag_prefix': 'RunDows-v', 'signing_public_key': public_raw}), encoding='utf-8')
    (source / 'Windows_Kurulum_Olustur.ps1').write_text('build', encoding='utf-8')
    (source / 'installer' / 'rundows.iss').write_text(
        '#define AppVersion "1.2.3"\n[Setup]\nAppName=RunDows', encoding='utf-8')
    key_path = tmp_path / 'rundows-test-private.key'
    key_path.write_text(key.private_bytes(serialization.Encoding.Raw,
                                          serialization.PrivateFormat.Raw,
                                          serialization.NoEncryption()).hex(), encoding='ascii')
    config = tmp_path / 'rundows-signing-test.json'
    enroll_key(config, APP, key_path, inspect_key(key_path)['fingerprint'])
    output = tmp_path / 'managed-output'
    calls = []
    emitted = []

    def runner(command, **kwargs):
        calls.append(command)
        script = Path(command[1]).name
        if script == 'local_source_prepare.py':
            env = dict(kwargs.get('env') or {})
            env.update(PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
            return subprocess.run(command, **{**kwargs, 'env': env})
        if script in {'paketleyici.py', 'profile_test_cli.py'}:
            return subprocess.CompletedProcess(command, 0, 'Preflight OK', '')
        if script == 'playlist_standard_build.py':
            args = command
            copied_source = Path(args[args.index('--source') + 1])
            package = copied_source / 'output' / 'RunDows-1.2.3-Setup-x64.exe'
            package.parent.mkdir(parents=True, exist_ok=True)
            pe = bytearray(256)
            pe[:2] = b'MZ'
            pe[60:64] = (128).to_bytes(4, 'little')
            pe[128:132] = b'PE\x00\x00'
            package.write_bytes(pe)
            return subprocess.CompletedProcess(command, 0, 'Build OK', '')
        raise AssertionError('Unexpected workflow command: ' + script)

    result = execute(APP, tmp_path / 'managed-source' / APP, package=True, output=output,
                     runner=runner, emit=emitted.append, local_source=source,
                     local_entrypoint=entry, sign_update=True, signing_config=config)
    assert result == 0
    assert [Path(command[1]).name for command in calls] == [
        'local_source_prepare.py', 'paketleyici.py', 'profile_test_cli.py', 'playlist_standard_build.py']
    evidence_line = next(line for line in emitted if line.startswith('AUTO_SIGNING_EVIDENCE='))
    evidence = json.loads(evidence_line.split('=', 1)[1])
    assert evidence['package_signature_verified'] and evidence['manifest_signature_verified']
    assert evidence['signed_receipt_signature_verified'] and evidence['published'] is False
    artifact = output / 'RunDows-1.2.3-Setup-x64.exe'
    manifest = output / 'RunDows-1.2.3-manifest.json'
    signature = output / 'RunDows-1.2.3-manifest.json.sig'
    public_pem = tmp_path / 'trusted-test.pem'
    public_pem.write_bytes(_pem(key.public_key()))
    verify_manifest(artifact, manifest, signature, public_pem, APP, VERSION)
    assert verify_release_artifact(artifact, artifact.with_name(artifact.name + '.sig'),
                                   public_pem, evidence['artifact_sha256'])['verified']
    assert not any('publish' in ' '.join(command).casefold() for command in calls)