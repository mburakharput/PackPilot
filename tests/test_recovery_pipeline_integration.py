"""Offline integration: synthetic PE/key/evidence and a fake GitHub boundary.

This is not a Windows installation, upgrade, live signature-key or release test.
"""
import hashlib
import json
import shutil
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from common_job_workspace import create, record, state
from common_job_test import execute as run_tests
from common_job_build import execute as build
from common_job_sign import execute as sign
from common_release_job import release_plan, draft, finalize
from common_release_final import approval_text
from signing_manager import enroll_key, fingerprint
from windows_install_test_gate import CHECKS


def private_file(path, key):
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return path


def public_file(path, key):
    path.write_bytes(key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    return path


@pytest.fixture
def built_job(tmp_path, monkeypatch):
    import common_job_source
    commit = 'a' * 40
    monkeypatch.setattr(common_job_source, 'run', lambda *args, **kwargs: commit if 'rev-parse' in args else '')
    job = create(tmp_path / 'Jobs', 'rundows', '1.2.3')
    source = job / 'source'
    (source / 'tests').mkdir()
    (source / 'Windows_Kurulum_Olustur.ps1').write_text('# synthetic recipe, never executed')
    record(job, 'source', {'commit': commit})

    def test_runner(command, **kwargs):
        report = next(a.split('=', 1)[1] for a in command if a.startswith('--junitxml='))
        from pathlib import Path
        Path(report).write_text('<testsuite><testcase name="synthetic-unit"/></testsuite>')
        return type('Result', (), {'returncode': 0})()

    run_tests(job, authorized=True, runner=test_runner)

    def build_runner(command, **kwargs):
        output = source / 'output'; output.mkdir()
        blob = bytearray(256); blob[:2] = b'MZ'; blob[60:64] = (128).to_bytes(4, 'little'); blob[128:132] = b'PE\x00\x00'
        (output / 'RunDows-1.2.3-Setup-x64.exe').write_bytes(blob)
        return type('Result', (), {'returncode': 0})()

    receipt = build(job, authorized=True, runner=build_runner)
    assert receipt['source_commit'] == commit
    return job, receipt


def test_dirty_sources_block_build_even_with_previous_test_success(built_job, monkeypatch):
    job, _ = built_job
    import common_job_source
    monkeypatch.setattr(common_job_source, 'run', lambda *args, **kwargs: 'a' * 40 if 'rev-parse' in args else ' M application.py')
    with pytest.raises(ValueError, match='değişmiş'):
        build(job, authorized=True, runner=lambda *a, **k: pytest.fail('build must not run'))


def test_metadata_failure_after_verified_publication_preserves_job(built_job, monkeypatch):
    import common_release_job
    import common_release_metadata
    job, receipt = built_job
    record(job, 'draft', {'plan': {'receipt': receipt}})
    monkeypatch.setattr(common_release_job, 'publish', lambda *a, **k: {'verified': True, 'draft': False})
    def fail_candidate(*args, **kwargs):
        raise OSError('simulated disk write failure')
    monkeypatch.setattr(common_release_metadata, 'create_candidate', fail_candidate)
    monkeypatch.setattr(common_release_job, 'cleanup', lambda *a, **k: pytest.fail('must preserve job'))
    with pytest.raises(RuntimeError, match='İş dosyaları korundu'):
        finalize(job, None, approval='synthetic approval', test_evidence='synthetic', test_signature='synthetic',
                 trusted_test_key='synthetic', clean=True)
    assert job.exists() and state(job)['steps']['remote_verify']['verified']


def test_full_offline_signed_release_chain_and_remote_revalidation(built_job, tmp_path):
    job, receipt = built_job
    publisher = Ed25519PrivateKey.generate()
    key_file = private_file(tmp_path / 'synthetic.key', publisher)
    pub_file = public_file(tmp_path / 'trusted-publisher.pem', publisher)
    config = tmp_path / 'signing.json'
    enroll_key(config, 'rundows', key_file, fingerprint(publisher))
    sign(job, config, pub_file)
    from common_release_signature_review import review as review_signatures
    checksum = job / 'output' / 'RunDows-1.2.3-Setup-x64.exe.sha256'
    original_checksum = checksum.read_bytes()
    checksum.write_text('0' * 64 + '  RunDows-1.2.3-Setup-x64.exe\n', encoding='ascii')
    with pytest.raises(ValueError, match='yan dosyasının içeriği'):
        review_signatures(release_plan(job), pub_file)
    checksum.write_bytes(original_checksum)
    plan = release_plan(job)
    assert len(plan['files']) == 7
    import copy
    forged = copy.deepcopy(plan)
    forged['source_commit'] = forged['receipt']['source_commit'] = 'b' * 40
    with pytest.raises(ValueError, match='İmzalı paket kaydı'):
        review_signatures(forged, pub_file)
    assert (job / 'output' / 'RunDows-1.2.3-Setup-x64.exe.signed-receipt.json.sig').exists()
    remote = {'draft': True, 'mutations': [], 'downloads': 0, 'corrupt': False}

    def api(*args):
        if args[0] == 'api':
            if args[-1].endswith('/releases?per_page=100'):
                return '[]'
            if args[1] == 'user':
                return json.dumps({'login': 'synthetic-release-owner'})
            if args[1] == 'repos/' + plan['repository']:
                return json.dumps({'full_name': 'mburakharput/Software-Releases',
                                   'id': 1432141709, 'private': False,
                                   'archived': False})
            return json.dumps({'id': 123, 'tag_name': plan['tag'], 'draft': remote['draft'], 'prerelease': False,
                               'author': {'login': 'synthetic-release-owner'},
                               'assets': [{'name': f['name']} for f in plan['files']]})
        if args[:2] == ('release', 'download'):
            remote['downloads'] += 1
            directory = args[args.index('--dir') + 1]
            from pathlib import Path
            for f in plan['files']:
                shutil.copyfile(f['path'], Path(directory) / f['name'])
            if remote['corrupt']:
                (Path(directory) / plan['files'][0]['name']).write_bytes(b'tampered remote installer')
            return ''
        remote['mutations'].append(args[:2])
        if args[:2] == ('release', 'create'):
            assert 'mburakharput/RunDows@' + 'a' * 40 in args[args.index('--notes') + 1]
        if args[:2] == ('release', 'edit'):
            remote['draft'] = False
        return ''

    draft(job, [], pub_file, authorized=True, api=api)
    issuer = Ed25519PrivateKey.generate()
    issuer_pub = public_file(tmp_path / 'independent-test-issuer.pem', issuer)
    log = tmp_path / 'windows-test.log'; log.write_text('synthetic independent test evidence')
    evidence = tmp_path / 'windows-tests.json'
    raw_key = publisher.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    data = {'schema': 1, 'platform': 'win32', 'app': 'rundows', 'version': '1.2.3', 'artifact_sha256': receipt['sha256'],
            'session_id': 'synthetic-session', 'machine_id': 'synthetic-test-machine',
            'installed_updater_key_sha256': hashlib.sha256(raw_key).hexdigest(),
            'checks': {name: {'status': 'passed', 'file': log.name, 'sha256': hashlib.sha256(log.read_bytes()).hexdigest()} for name in CHECKS}}
    evidence.write_text(json.dumps(data), encoding='utf-8')
    sig = tmp_path / 'test.sig'; sig.write_bytes(issuer.sign(evidence.read_bytes()))
    with pytest.raises(ValueError, match='açık onay'):
        finalize(job, pub_file, approval='', test_evidence=evidence, test_signature=sig, trusted_test_key=issuer_pub, api=api)
    assert ('release', 'edit') not in remote['mutations']
    from common_release_final import first_release_approval
    first_approval = first_release_approval(approval_text(plan))
    remote['corrupt'] = True
    with pytest.raises(ValueError, match='SHA-256'):
        finalize(job, pub_file, approval=first_approval, first_release=True, test_evidence=evidence,
                 test_signature=sig, trusted_test_key=issuer_pub, api=api)
    assert ('release', 'edit') not in remote['mutations']
    remote['corrupt'] = False
    result = finalize(job, pub_file, approval=first_approval, first_release=True, test_evidence=evidence,
                      test_signature=sig, trusted_test_key=issuer_pub, api=api)
    assert result['verified'] and result['draft'] is False
    assert remote['downloads'] == 5  # existing draft assets and final release are independently downloaded
    assert state(job)['steps']['remote_verify'] == result
    candidate = job.parent / (job.name + '.metadata') / 'latest.candidate.json'
    assert json.loads(candidate.read_text())['status'] == 'candidate'
    assert not candidate.with_name('latest.json').exists()
