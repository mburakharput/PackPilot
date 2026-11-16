import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from common_artifact_receipt import create
from common_receipt_signing import sign
from common_job_workspace import create as create_job, record as record_job, state
from common_operation_queue import OperationQueue
from operation_history import OperationHistory
import recovery_cli
from common_evidence_status import review_status
from receipt_store import store
from signing_manager import enroll_key, fingerprint
from signed_package_import import review_existing_package, link_review_to_job


def _pem_files(directory, prefix, key):
    private = directory / f'{prefix}-private.pem'
    public = directory / f'{prefix}-public.pem'
    private.write_bytes(key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()))
    public.write_bytes(key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    return private, public


def _signed_rundows_package(directory):
    artifact = directory / 'RunDows-1.2.3-Setup-x64.exe'
    pe = bytearray(256)
    pe[:2] = b'MZ'
    pe[60:64] = (128).to_bytes(4, 'little')
    pe[128:132] = b'PE\x00\x00'
    artifact.write_bytes(pe)

    publisher = Ed25519PrivateKey.generate()
    private, trusted_public = _pem_files(directory, 'publisher', publisher)
    config = directory / 'signing.json'
    enroll_key(config, 'rundows', private, fingerprint(publisher))
    receipt = create(artifact, 'rundows', '1.2.3', commit='a' * 40)
    store(artifact, receipt)
    sign(artifact, receipt, config, trusted_public)
    return artifact, trusted_public


def _signed_legacy_build_receipt_package(directory):
    artifact = directory / 'RunDows-1.2.3-Setup-x64.exe'
    pe = bytearray(256)
    pe[:2] = b'MZ'
    pe[60:64] = (128).to_bytes(4, 'little')
    pe[128:132] = b'PE\x00\x00'
    artifact.write_bytes(pe)
    publisher = Ed25519PrivateKey.generate()
    private, trusted_public = _pem_files(directory, 'publisher', publisher)
    config = directory / 'signing.json'
    enroll_key(config, 'rundows', private, fingerprint(publisher))
    from build_receipt import receipt as build_receipt
    from common_artifact_receipt import create as source_receipt
    legacy_receipt = build_receipt(artifact, 'rundows', '1.2.3', kind='windows')
    store(artifact, legacy_receipt)
    sign(artifact, source_receipt(artifact, 'rundows', '1.2.3', commit='a' * 40),
         config, trusted_public)
    return artifact, trusted_public


def _managed_rundows_build_job(jobs, app, version, monkeypatch, public_key='0' * 64):
    import common_job_source
    from test_recipes import describe
    from build_receipt import sha256
    commit = 'a' * 40
    monkeypatch.setattr(common_job_source, 'run',
                        lambda *args, **kwargs: commit if 'rev-parse' in args else '')
    job = create_job(jobs, app, version)
    source = job / 'source'
    (source / 'tests').mkdir()
    (source / 'release-config.json').write_text(json.dumps({
        'version': version, 'repository': 'mburakharput/uygulama-guncellemeleri',
        'asset_prefix': 'RunDows', 'tag_prefix': 'RunDows-v',
        'signing_public_key': public_key}), encoding='utf-8')
    (source / 'Windows_Kurulum_Olustur.ps1').write_text('build', encoding='utf-8')
    (source / 'tests' / 'test_sample.py').write_text('def test_sample(): assert True\n', encoding='utf-8')
    record_job(job, 'source', {'commit': commit})
    report = job / 'tests.xml'
    report.write_text('<testsuite><testcase name="sample" /></testsuite>', encoding='utf-8')
    recipe = describe(source, app, version)
    record_job(job, 'test', {'commit': commit, 'report': report.name,
                             'sha256': sha256(report), 'recipe': recipe, 'tests': 1})
    artifact = job / 'output' / f'RunDows-{version}-Setup-x64.exe'
    pe = bytearray(256)
    pe[:2] = b'MZ'
    pe[60:64] = (128).to_bytes(4, 'little')
    pe[128:132] = b'PE\x00\x00'
    artifact.write_bytes(pe)
    receipt = create(artifact, app, version, commit=commit)
    store(artifact, receipt)
    record_job(job, 'build', {'artifact': artifact.name, 'receipt': receipt})
    return job, artifact


def test_signed_package_is_reviewed_but_never_release_ready(tmp_path):
    artifact, trusted_public = _signed_rundows_package(tmp_path)
    result = review_existing_package('rundows', artifact, trusted_public)
    assert result['package_integrity_verified'] is True
    assert result['package_signature_verified'] is True
    assert result['updater_manifest_verified'] is True
    assert result['source_receipt_verified'] is True
    assert result['release_eligible'] is False
    assert result['published'] is False
    assert 'independent_windows_install_update_test' in result['missing']
    assert 'explicit_release_preflight_and_approval' in result['missing']


def test_legacy_build_receipt_package_verifies_read_only_but_keeps_missing_evidence(tmp_path):
    artifact, trusted_public = _signed_legacy_build_receipt_package(tmp_path)
    receipt_path = Path(str(artifact) + '.receipt.json')
    original_receipt = receipt_path.read_bytes()
    original_artifact = artifact.read_bytes()
    result = review_existing_package('rundows', artifact, trusted_public)
    assert result['receipt_format'] == 'legacy-build-receipt'
    assert result['package_integrity_verified'] is True
    assert result['package_signature_verified'] is True
    assert result['updater_manifest_verified'] is True
    assert result['source_receipt_verified'] is False
    assert result['test_evidence_verified'] is False
    assert 'previous_test_evidence' in result['missing']
    assert result['release_eligible'] is False
    assert receipt_path.read_bytes() == original_receipt
    assert artifact.read_bytes() == original_artifact


def test_signed_package_expected_target_version_mismatch_is_rejected(tmp_path):
    artifact, trusted_public = _signed_rundows_package(tmp_path)
    with pytest.raises(ValueError, match='güncelleme hedefiyle uyuşmuyor'):
        review_existing_package('rundows', artifact, trusted_public, expected_version='1.2.4')


def test_missing_updater_manifest_blocks_signature_review(tmp_path):
    artifact, trusted_public = _signed_rundows_package(tmp_path)
    (tmp_path / 'RunDows-1.2.3-manifest.json').unlink()
    result = review_existing_package('rundows', artifact, trusted_public)
    assert result['package_integrity_verified'] is True
    assert result['package_signature_verified'] is False
    assert 'updater_manifest' in result['missing']
    assert result['release_eligible'] is False


def test_wrong_trusted_key_is_rejected_without_release_readiness(tmp_path):
    artifact, _ = _signed_rundows_package(tmp_path)
    _, wrong_public = _pem_files(tmp_path, 'wrong', Ed25519PrivateKey.generate())
    result = review_existing_package('rundows', artifact, wrong_public)
    assert result['package_signature_verified'] is False
    assert result['updater_manifest_verified'] is False
    assert result['problems']
    assert result['release_eligible'] is False


def test_receipt_for_different_application_is_rejected(tmp_path):
    artifact, trusted_public = _signed_rundows_package(tmp_path)
    with pytest.raises(ValueError, match='seçilen uygulamayla uyuşmuyor'):
        review_existing_package('mediasist', artifact, trusted_public)


def test_invalid_sidecar_checksum_blocks_review(tmp_path):
    artifact, trusted_public = _signed_rundows_package(tmp_path)
    checksum = artifact.with_name(artifact.name + '.sha256')
    checksum.write_text('0' * 64 + '  ' + artifact.name + '\n', encoding='ascii')
    result = review_existing_package('rundows', artifact, trusted_public)
    assert result['package_signature_verified'] is False
    assert 'SHA-256 yan dosyası paketle uyuşmuyor' in result['problems']
    assert result['release_eligible'] is False


def test_review_links_to_managed_job_without_claiming_build_or_tests(tmp_path):
    artifact, trusted_public = _signed_rundows_package(tmp_path)
    jobs = tmp_path / 'Jobs'
    job = create_job(jobs, 'rundows', '1.2.3')
    linked = link_review_to_job(job, artifact, trusted_public)
    steps = state(job)['steps']
    assert linked['review']['package_signature_verified'] is True
    assert linked['release_eligible'] is False
    assert linked['managed_build_recorded'] is False
    assert linked['tests_recorded'] is False
    assert steps == {}
    assert (job / 'review-evidence' / 'signed-package-import.json').is_file()
    status = review_status(job)
    assert status['signed_package']['status'] == 'verified'
    assert status['stages']['build'] == 'missing'
    assert status['stages']['test'] == 'missing'
    assert status['release_eligible'] is False


def test_import_link_rejects_version_mismatch_and_preserves_job(tmp_path):
    artifact, trusted_public = _signed_rundows_package(tmp_path)
    job = create_job(tmp_path / 'Jobs', 'rundows', '1.2.4')
    with pytest.raises(ValueError, match='sürümü yönetilen işlemin sürümüyle uyuşmuyor'):
        link_review_to_job(job, artifact, trusted_public)
    assert not (job / 'review-evidence').exists()


def test_linked_import_is_invalidated_if_package_bytes_change(tmp_path):
    artifact, trusted_public = _signed_rundows_package(tmp_path)
    job = create_job(tmp_path / 'Jobs', 'rundows', '1.2.3')
    link_review_to_job(job, artifact, trusted_public)
    artifact.write_bytes(b'changed after review')
    status = review_status(job)
    assert status['signed_package']['status'] == 'invalid'
    assert status['release_eligible'] is False


def test_import_finds_same_artifact_build_and_test_evidence_by_path_and_sha(tmp_path):
    artifact, trusted_public = _signed_rundows_package(tmp_path)
    queue = OperationQueue(tmp_path / 'operation-queue.json')
    job = queue.record_external_result('rundows', 'main-local-test-package', True,
                                       ['source', 'tests', 'build'])
    history = OperationHistory(queue.path)
    history.record_file(job, artifact)
    result = review_existing_package('rundows', artifact, trusted_public,
                                     history_path=queue.path)
    prior = result['previous_operation_evidence'][-1]
    assert prior['job_id'] == job
    assert prior['artifact_file_evidence_verified'] is True
    assert result['build_evidence_verified'] is False
    assert result['test_evidence_verified'] is False
    assert 'previous_test_evidence' in result['missing']


def test_signed_package_does_not_inherit_missing_test_evidence(tmp_path):
    artifact, trusted_public = _signed_rundows_package(tmp_path)
    queue = OperationQueue(tmp_path / 'operation-queue.json')
    job = queue.record_external_result('rundows', 'main-local-test-package', True,
                                       ['source', 'build'])
    OperationHistory(queue.path).record_file(job, artifact)
    result = review_existing_package('rundows', artifact, trusted_public,
                                     history_path=queue.path)
    assert result['build_evidence_verified'] is False
    assert result['test_evidence_verified'] is False
    assert 'previous_test_evidence' in result['missing']
    assert result['release_eligible'] is False


def test_other_same_app_job_cannot_supply_evidence_for_selected_package(tmp_path):
    artifact, trusted_public = _signed_rundows_package(tmp_path)
    other = tmp_path / 'other-RunDows-1.2.3-Setup-x64.exe'
    other.write_bytes(artifact.read_bytes())
    queue = OperationQueue(tmp_path / 'operation-queue.json')
    job = queue.record_external_result('rundows', 'main-local-test-package', True,
                                       ['source', 'tests', 'build'])
    OperationHistory(queue.path).record_file(job, other)
    result = review_existing_package('rundows', artifact, trusted_public,
                                     history_path=queue.path)
    assert result['previous_operation_evidence'] == []
    assert result['build_evidence_verified'] is False
    assert result['test_evidence_verified'] is False


def test_review_offers_sign_continuation_for_exact_managed_tested_build(tmp_path, monkeypatch):
    job, artifact = _managed_rundows_build_job(tmp_path / 'Jobs', 'rundows', '1.2.3', monkeypatch)
    trusted = tmp_path / 'trusted.pem'
    trusted.write_bytes(_pem_files(tmp_path, 'trusted', Ed25519PrivateKey.generate())[1].read_bytes())
    result = review_existing_package('rundows', artifact, trusted,
                                     jobs_directory=tmp_path / 'Jobs',
                                     history_path=tmp_path / 'operation-queue.json')
    managed = result['managed_job_evidence']
    assert managed['job_path'] == str(job)
    assert managed['build_evidence_verified'] is True
    assert managed['test_evidence_verified'] is True
    assert managed['continuation_stage'] == 'sign'
    assert result['package_signature_verified'] is False
    assert result['release_eligible'] is False


def test_recovery_import_resumes_only_sign_for_exact_managed_build(tmp_path, monkeypatch, capsys):
    import automatic_signing
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(serialization.Encoding.Raw,
                                           serialization.PublicFormat.Raw)
    public_hex = public.hex()
    monkeypatch.setattr(automatic_signing, 'PINNED_UPDATE_PUBLIC_KEYS', {'rundows': public_hex})
    monkeypatch.setattr(Path, 'home', classmethod(lambda cls: tmp_path))
    jobs = tmp_path / 'Jobs'
    job, artifact = _managed_rundows_build_job(jobs, 'rundows', '1.2.3', monkeypatch, public_hex)
    config = tmp_path / '.paketleme-merkezi-signing.json'
    private = tmp_path / 'managed-resume-test-key.key'
    private.write_text(key.private_bytes(serialization.Encoding.Raw,
                                         serialization.PrivateFormat.Raw,
                                         serialization.NoEncryption()).hex(), encoding='ascii')
    enroll_key(config, 'rundows', private, fingerprint(key))
    before_bytes = artifact.read_bytes()
    before_state = state(job)['steps']

    code = recovery_cli.main(['import-package', '--jobs', str(jobs), '--app', 'rundows',
                              '--artifact', str(artifact), '--expected-version', '1.2.3'])
    captured = capsys.readouterr().out
    result = json.loads(captured[captured.index('{'):])
    after_state = state(job)['steps']

    assert code == 0
    assert result['continued_from'] == 'sign'
    assert result['review']['package_signature_verified'] is True
    assert result['review']['updater_manifest_verified'] is True
    assert artifact.read_bytes() == before_bytes
    assert after_state['source'] == before_state['source']
    assert after_state['test'] == before_state['test']
    assert after_state['build'] == before_state['build']
    assert after_state['sign']['sha256'] == before_state['build']['receipt']['sha256']
    assert set(('source', 'test', 'build', 'sign')).issubset(after_state)


def test_recovery_cli_import_does_not_promote_managed_stages(tmp_path, capsys):
    artifact, trusted_public = _signed_rundows_package(tmp_path)
    job = create_job(tmp_path / 'Jobs', 'rundows', '1.2.3')
    code = recovery_cli.main([
        'import-package', '--job', str(job), '--app', 'rundows',
        '--artifact', str(artifact), '--trusted-key', str(trusted_public),
    ])
    assert code == 0
    assert state(job)['steps'] == {}
    assert json.loads(capsys.readouterr().out)['release_eligible'] is False


def test_recovery_cli_import_creates_owned_review_job_when_none_selected(tmp_path, capsys):
    artifact, trusted_public = _signed_rundows_package(tmp_path)
    jobs = tmp_path / 'Jobs'
    code = recovery_cli.main([
        'import-package', '--jobs', str(jobs), '--app', 'rundows',
        '--artifact', str(artifact), '--trusted-key', str(trusted_public),
    ])
    captured = capsys.readouterr().out
    output = json.loads(captured[captured.index('{'):])
    assert code == 0
    assert output['created_job'].startswith(str(jobs))
    assert f"JOB_CREATED={output['created_job']}" in captured
    assert state(output['created_job'])['steps'] == {}
    assert output['release_eligible'] is False


def test_automatic_import_uses_pinned_app_key_and_never_promotes_missing_tests(tmp_path, capsys, monkeypatch):
    artifact, trusted_public = _signed_rundows_package(tmp_path)
    key = serialization.load_pem_public_key(trusted_public.read_bytes())
    raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    import automatic_signing
    monkeypatch.setattr(automatic_signing, 'PINNED_UPDATE_PUBLIC_KEYS', {'rundows': raw})
    jobs = tmp_path / 'Jobs'
    code = recovery_cli.main([
        'import-package', '--jobs', str(jobs), '--app', 'rundows',
        '--artifact', str(artifact), '--expected-version', '1.2.3',
    ])
    captured = capsys.readouterr().out
    output = json.loads(captured[captured.index('{'):])
    assert code == 0
    assert output['review']['package_signature_verified'] is True
    assert output['review']['updater_manifest_verified'] is True
    assert output['review']['test_evidence_verified'] is False
    assert 'previous_test_evidence' in output['review']['missing']
    assert output['review']['release_eligible'] is False
    assert state(output['created_job'])['steps'] == {}


def test_invalid_package_does_not_create_review_job(tmp_path, capsys, monkeypatch):
    artifact, trusted_public = _signed_rundows_package(tmp_path)
    key = serialization.load_pem_public_key(trusted_public.read_bytes())
    raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    import automatic_signing
    monkeypatch.setattr(automatic_signing, 'PINNED_UPDATE_PUBLIC_KEYS', {'rundows': raw})
    artifact.write_bytes(b'changed')
    jobs = tmp_path / 'Jobs'
    with pytest.raises(ValueError):
        recovery_cli.main(['import-package', '--jobs', str(jobs), '--app', 'rundows',
                           '--artifact', str(artifact)])
    assert not jobs.exists()


def test_recorded_sign_hash_cannot_override_invalid_cryptographic_signature(tmp_path, monkeypatch):
    from build_receipt import sha256
    key = Ed25519PrivateKey.generate()
    private, public = _pem_files(tmp_path, 'publisher', key)
    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    job, artifact = _managed_rundows_build_job(tmp_path / 'Jobs', 'rundows', '1.2.3', monkeypatch, raw)
    config = tmp_path / 'signing.json'
    enroll_key(config, 'rundows', private, fingerprint(key))
    from common_job_sign import execute
    execute(job, config, public)
    artifact.with_name(artifact.name + '.sig').write_bytes(bytes(64))
    assert state(job)['steps']['sign']['sha256'] == sha256(artifact)
    report = review_existing_package('rundows', artifact, public,
        jobs_directory=tmp_path / 'Jobs', history_path=tmp_path / 'history.json')
    assert report['package_signature_verified'] is False
    assert report['updater_manifest_verified'] is False
    assert report['managed_job_evidence']['sign_evidence_verified'] is False
    assert report['release_eligible'] is False
