import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import local_delivery as delivery
from common_job_workspace import state
from recovery_storage import read, write


@pytest.fixture
def source(tmp_path):
    folder = tmp_path / 'personal'
    folder.mkdir()
    (folder / 'manifest.json').write_text(json.dumps({
        'name': 'e-okul-yardimcisi', 'manifest_version': 3, 'version': '1.2.3',
        'background': {'service_worker': 'background.js'},
        'action': {'default_popup': 'popup.html'}}), encoding='utf-8')
    (folder / 'background.js').write_text('console.log("valid");', encoding='utf-8')
    (folder / 'popup.html').write_text('<html>test</html>', encoding='utf-8')
    (folder / '.env.local').write_text('SECRET=never-upload-this', encoding='utf-8')
    return folder


def prepare(tmp_path, source, **kwargs):
    # Actual source copy, preflight and ZIP build. Test runner is injected only
    # to make these upload-policy tests independent of a Node installation.
    kwargs.setdefault('tester', lambda *_a, **_k: {
        'mode': 'extension-checks', 'command_count': 2, 'fingerprints': {}})
    return delivery.prepare(tmp_path / 'Jobs', 'e-okul-yardimcisi', '1.2.3',
                            source, source / 'manifest.json', emit=lambda _: None, **kwargs)


class GitHub:
    def __init__(self):
        self.release = None
        self.files = {}
        self.calls = []
        self.corrupt = False
        self.interrupt_upload = False

    def __call__(self, *cmd):
        self.calls.append(cmd)
        if cmd[0] == 'api':
            if cmd[1] == 'user':
                return json.dumps({'login': 'test-owner'})
            if '/releases/tags/' in cmd[1] and self.release:
                return json.dumps({**self.release, 'assets': [{'name': n} for n in self.files]})
            raise subprocess.CalledProcessError(1, cmd, stderr='HTTP 404 Not Found')
        if cmd[:2] == ('release', 'create'):
            assert '--draft' in cmd and '--prerelease' in cmd
            self.release = {'tag_name': cmd[2], 'draft': True, 'prerelease': True,
                            'author': {'login': 'test-owner'}, 'id': 123}
        elif cmd[:2] == ('release', 'upload'):
            assert '--clobber' not in cmd
            for name in cmd[5:]:
                path = Path(name)
                self.files[path.name] = path.read_bytes()
                if self.interrupt_upload:
                    self.interrupt_upload = False
                    raise RuntimeError('connection interrupted')
        elif cmd[:2] == ('release', 'download'):
            folder = Path(cmd[cmd.index('--dir') + 1])
            for name, data in self.files.items():
                (folder / name).write_bytes(data + (b'tamper' if self.corrupt else b''))
        else:
            pytest.fail('Unexpected remote mutation: ' + str(cmd))
        return ''


def test_actual_local_zip_draft_pipeline_preserves_original_and_verifies_bytes(tmp_path, source):
    original = {p.name: p.read_bytes() for p in source.iterdir()}
    job = prepare(tmp_path, source)
    assert state(job)['steps']['source']['commit'] is None
    assert state(job)['steps']['build']['receipt']['source_kind'] == 'local-snapshot'
    api = GitHub()
    result = delivery.upload(job, authorized=True, api=api)
    assert result['verified'] and result['draft'] and not result['published']
    assert not result['updater_release'] and '-candidate-' in result['tag']
    assert len(api.files) == 3
    assert not any(name.startswith('.env') for name in api.files)
    assert b'never-upload-this' not in b''.join(api.files.values())
    assert {p.name: p.read_bytes() for p in source.iterdir()} == original
    assert read(job / 'candidate-upload-verified.json') == result


def test_no_authorization_means_no_remote_call(tmp_path, source):
    job = prepare(tmp_path, source)
    with pytest.raises(ValueError, match='açık onay'):
        delivery.upload(job, api=lambda *_: pytest.fail('network called'))


def test_test_failure_never_reaches_build(tmp_path, source):
    calls = []
    def runner(command, **kwargs):
        calls.append(command)
        return subprocess.run(command, **kwargs)
    def failed(*args, **kwargs):
        raise RuntimeError('tests failed')
    with pytest.raises(RuntimeError, match='tests failed'):
        prepare(tmp_path, source, runner=runner, tester=failed)
    assert not any('--package' in command for command in calls)


def test_source_mutation_during_tests_blocks_build(tmp_path, source):
    def changed(app, root, version, **kwargs):
        (root / 'background.js').write_text('tampered', encoding='utf-8')
        return {'mode': 'extension-checks', 'command_count': 1}
    with pytest.raises(ValueError, match='girdisi değişmiş'):
        prepare(tmp_path, source, tester=changed)


def test_tampered_remote_download_never_records_success(tmp_path, source):
    job = prepare(tmp_path, source)
    api = GitHub()
    api.corrupt = True
    with pytest.raises(ValueError, match='Uzak aday dosyası'):
        delivery.upload(job, authorized=True, api=api)
    assert not (job / 'candidate-upload-verified.json').exists()


def test_partial_upload_retries_only_missing_files_without_rebuild(tmp_path, source):
    job = prepare(tmp_path, source)
    api = GitHub()
    api.interrupt_upload = True
    with pytest.raises(RuntimeError, match='connection interrupted'):
        delivery.upload(job, authorized=True, api=api)
    assert len(api.files) == 1
    result = delivery.upload(job, authorized=True, api=api)
    assert result['verified'] and len(api.files) == 3
    assert sum(c[:2] == ('release', 'create') for c in api.calls) == 1


def test_modified_package_blocks_retry_before_network(tmp_path, source):
    job = prepare(tmp_path, source)
    artifact = job / 'output' / state(job)['steps']['build']['artifact']
    artifact.write_bytes(b'broken')
    with pytest.raises(ValueError):
        delivery.upload(job, authorized=True, api=lambda *_: pytest.fail('network called'))


def test_modified_saved_repository_blocks_retry(tmp_path, source):
    job = prepare(tmp_path, source)
    api = GitHub()
    delivery.upload(job, authorized=True, api=api)
    path = job / 'candidate-upload.json'
    data = read(path)
    data['repository'] = 'attacker/repo'
    write(path, data)
    with pytest.raises(ValueError, match='hedefi değiştirilmiş'):
        delivery.upload(job, authorized=True, api=lambda *_: pytest.fail('network called'))


def test_foreign_owned_draft_is_not_modified(tmp_path, source):
    job = prepare(tmp_path, source)
    api = GitHub()
    delivery.upload(job, authorized=True, api=api)
    api.release['author']['login'] = 'someone-else'
    before = len(api.calls)
    with pytest.raises(ValueError, match='bu oturumun hesabına ait değil'):
        delivery.upload(job, authorized=True, api=api)
    assert not any(c[:2] in [('release', 'upload'), ('release', 'create')] for c in api.calls[before:])


def test_local_build_cancellation_preserves_job_without_upload(tmp_path, source):
    with pytest.raises(InterruptedError):
        prepare(tmp_path, source, cancelled=lambda: True)
    jobs = list((tmp_path / 'Jobs').glob('job-*/.job-owner.json'))
    assert len(jobs) == 1
    assert (jobs[0].parent / 'source' / 'manifest.json').exists()


def test_cleanup_preserves_original_package_and_evidence(tmp_path, source):
    original = {p.name: p.read_bytes() for p in source.iterdir()}
    job = prepare(tmp_path, source)
    api = GitHub()
    delivery.upload(job, authorized=True, api=api)
    artifact = job / 'output' / state(job)['steps']['build']['artifact']
    before = artifact.read_bytes()
    assert delivery.cleanup_source(job, authorized=True, api=api)
    assert not list((job / 'source').iterdir())
    assert artifact.read_bytes() == before
    assert (job / 'local-inputs.json').is_file()
    assert {p.name: p.read_bytes() for p in source.iterdir()} == original


def test_cleanup_removes_readonly_source_copy(tmp_path, source):
    import stat
    job = prepare(tmp_path, source)
    api = GitHub()
    delivery.upload(job, authorized=True, api=api)
    manifest = job / 'source' / 'manifest.json'
    manifest.chmod(stat.S_IREAD)
    assert delivery.cleanup_source(job, authorized=True, api=api)
    assert not list((job / 'source').iterdir())
    assert (source / 'manifest.json').exists()


def test_remote_tamper_prevents_source_cleanup(tmp_path, source):
    job = prepare(tmp_path, source)
    api = GitHub()
    delivery.upload(job, authorized=True, api=api)
    api.corrupt = True
    with pytest.raises(ValueError, match='uzak dosya özeti'):
        delivery.cleanup_source(job, authorized=True, api=api)
    assert (job / 'source' / 'manifest.json').exists()


def test_private_key_prevents_source_cleanup(tmp_path, source):
    job = prepare(tmp_path, source)
    api = GitHub()
    delivery.upload(job, authorized=True, api=api)
    key = job / 'source' / 'personal.pem'
    key.write_text('PRIVATE KEY')
    with pytest.raises(ValueError, match='gizli dosya'):
        delivery.cleanup_source(job, authorized=True, api=api)
    assert key.exists()


def test_windows_candidate_capture_and_upload(tmp_path):
    root = tmp_path / 'windows-project'
    (root / 'installer').mkdir(parents=True)
    (root / 'tests').mkdir()
    (root / 'tests' / 'test_app.py').write_text('def test_app(): assert True')
    (root / 'main.py').write_text("APP_VERSION = '1.2.3'\n")
    (root / 'release-config.json').write_text('{"app_name":"RunDows","version":"1.2.3"}')
    (root / 'requirements.txt').write_text('pytest')
    (root / 'Windows_Kurulum_Olustur.ps1').write_text('Write-Output "build"')
    (root / 'installer' / 'rundows.iss').write_text('#define AppName "RunDows"\n[Setup]\nAppName={#AppName}')
    def runner(command, **kwargs):
        if Path(command[1]).name != 'playlist_standard_build.py':
            return subprocess.run(command, **kwargs)
        copied = Path(command[command.index('--source') + 1])
        output = copied / 'output'
        output.mkdir()
        pe = bytearray(256)
        pe[:2] = b'MZ'
        pe[60:64] = (128).to_bytes(4, 'little')
        pe[128:132] = b'PE\x00\x00'
        (output / 'RunDows-1.2.3-Setup-x64.exe').write_bytes(pe)
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    job = delivery.prepare(tmp_path / 'Jobs', 'rundows', '1.2.3', root, root / 'main.py',
        runner=runner, tester=lambda *_a, **_kw: {'mode': 'pytest', 'command_count': 1}, emit=lambda _: None)
    api = GitHub()
    result = delivery.upload(job, authorized=True, api=api)
    assert result['verified'] and 'RunDows-1.2.3-Setup-x64.exe' in result['files']
    assert not result['updater_release']
