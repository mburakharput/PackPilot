"""Common, exact release-config binding: local snapshots and runtime payloads."""
import json
import struct
import zlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from generic_job_evidence import ACTIVE, record_controlled_repository_binding, record_controlled_signing_key_binding, recheck_inputs
from local_source_prepare import _file_manifest
from release_center_profiles import save_mapping
from release_config_binding import (bind, copy_payload, decode, digest, effective_config,
                                    github_source_repository, pyinstaller_config,
                                    verify_fields, verify_python_payload)

REPO_ID = 123456789
TARGET = {'id': REPO_ID, 'repository': 'example/Current', 'private': False}


@pytest.fixture
def project(tmp_path):
    source = tmp_path / 'source'
    source.mkdir()
    cfg = source / 'release-config.json'
    cfg.write_text(json.dumps({'repository': 'example/Old', 'version': '1.2.3',
                               'signing_public_key': '', 'tag_prefix': 'Example-v', 'other': {'preserve': 1}}))
    (source / 'app.py').write_text('print(1)')
    mapping = tmp_path / 'release-center.json'
    save_mapping(mapping, default='example/Stale', default_repository_id=REPO_ID)
    return source, cfg, mapping


def resolve(repo_id):
    assert repo_id == REPO_ID
    return TARGET.copy()


def test_controlled_repository_and_key_chain_preserves_original(project, tmp_path):
    source, cfg, mapping = project
    original = cfg.read_bytes()
    snapshot = tmp_path / 'original'; snapshot.mkdir()
    (snapshot / cfg.name).write_bytes(original)
    context = {'source': source, 'files': _file_manifest(source)[0], 'technology': 'source-windows-setup'}
    token = ACTIVE.set(context)
    try:
        proof = bind(source, mapping, resolver=resolve)
        assert decode(cfg.read_bytes()) == {**decode(original), 'repository': TARGET['repository'], 'repository_id': REPO_ID}
        before_key = cfg.read_bytes()
        data = decode(before_key); data['signing_public_key'] = 'a' * 64
        cfg.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
        record_controlled_signing_key_binding(source, before_key)
        recheck_inputs(context)
        proof.update(final=digest(cfg.read_bytes()), bound_public_key='a' * 64)
        assert effective_config(snapshot, proof) == data
        assert (snapshot / cfg.name).read_bytes() == original
        assert context['files'][cfg.name] == digest(original)
    finally:
        ACTIVE.reset(token)


@pytest.mark.parametrize('bad', [{'id': 99}, {'private': True}, {'repository': 'example/../invalid'}])
def test_invalid_target_never_rewrites_source(project, bad):
    source, cfg, mapping = project
    before = cfg.read_bytes()
    with pytest.raises(ValueError):
        bind(source, mapping, resolver=lambda _: {**TARGET, **bad})
    assert cfg.read_bytes() == before


def test_source_repo_cannot_be_release_target(project):
    source, cfg, mapping = project
    before = cfg.read_bytes()
    with pytest.raises(ValueError, match='aynı olamaz'):
        bind(source, mapping, resolver=resolve, source_repository='Example/current')
    assert cfg.read_bytes() == before
    assert github_source_repository('https://github.com/example/current.git') == 'example/current'
    assert github_source_repository('https://github.com.evil.example/example/current') is None


def test_no_opt_in_or_no_configured_id_does_not_call_api(project, tmp_path):
    source, cfg, mapping = project
    cfg.write_text('{"version":"1.2.3"}')
    assert bind(source, mapping, resolver=lambda _: pytest.fail('unexpected API')) is None
    cfg.write_text('{"repository":"example/Old"}')
    assert bind(source, tmp_path / 'absent.json', resolver=lambda _: pytest.fail('unexpected API')) is None
    assert cfg.read_text() == '{"repository":"example/Old"}'


def test_duplicate_json_and_unapproved_fields_rejected(project):
    source, cfg, mapping = project
    original = cfg.read_bytes()
    context = {'source': source, 'files': _file_manifest(source)[0], 'technology': 'source-windows-setup'}
    token = ACTIVE.set(context)
    try:
        cfg.write_text(json.dumps({**decode(original), 'repository': TARGET['repository'],
                                   'repository_id': REPO_ID, 'version': '9.9.9'}))
        with pytest.raises(ValueError, match='Yalnızca'):
            record_controlled_repository_binding(source, original, TARGET)
    finally:
        ACTIVE.reset(token)
    cfg.write_text('{"repository":"example/Old","repository":"example/Other"}')
    with pytest.raises(ValueError, match='yineleniyor'):
        bind(source, mapping, resolver=resolve)


@pytest.mark.parametrize('runtime', ['dotnet-publish', 'electron-resources', 'owned-powershell-dist'])
def test_bound_runtime_sidecar_is_exact_and_tampering_rejected(project, tmp_path, runtime):
    source, cfg, mapping = project
    proof = bind(source, mapping, resolver=resolve)
    args = SimpleNamespace(release_config_binding=proof)
    destination = tmp_path / runtime; destination.mkdir()
    copy_payload(args, source, destination)
    assert (destination / cfg.name).read_bytes() == cfg.read_bytes()
    assert proof['payload_verified'] is True
    (destination / cfg.name).write_text('{"repository":"example/Tampered"}')
    with pytest.raises(ValueError, match='farklı'):
        copy_payload(args, source, destination)


def carchive(path, data, compressed=True):
    payload = zlib.compress(data) if compressed else data
    name = b'release-config.json\0'
    toc = struct.pack('!IIIIBc', 18 + len(name), 0, len(payload), len(data), int(compressed), b'x') + name
    cookie = struct.pack('!8sIIII64s', b'MEI\x0c\x0b\x0a\x0b\x0e', len(payload) + len(toc) + 88,
                         len(payload), len(toc), 313, b'python313.dll')
    path.write_bytes(b'MZ' + b'\0' * 128 + payload + toc + cookie)


@pytest.mark.parametrize('compressed', [True, False])
def test_python_archive_embedded_config_and_spec_missing(project, tmp_path, compressed):
    source, cfg, mapping = project
    proof = bind(source, mapping, resolver=resolve)
    args = SimpleNamespace(release_config_binding=proof)
    exe = tmp_path / 'sample.exe'
    carchive(exe, cfg.read_bytes(), compressed)
    assert pyinstaller_config(exe) == cfg.read_bytes()
    assert verify_python_payload(args, source, exe)
    assert proof['payload_verified']
    carchive(exe, b'{"bad":true}', compressed)
    with pytest.raises(ValueError, match='farklı'):
        verify_python_payload(args, source, exe)
    exe.write_bytes(b'MZ')
    with pytest.raises(ValueError, match='datas'):
        verify_python_payload(args, source, exe)


def test_id_preserves_rename_and_rejects_change():
    config = {'repository': 'example/Old', 'repository_id': REPO_ID}
    verify_fields(config, 'example/Current', REPO_ID)
    with pytest.raises(ValueError, match='kimliği'):
        verify_fields(config, 'example/Current', REPO_ID + 1)
    with pytest.raises(ValueError, match='kimliği'):
        verify_fields(config, 'example/Current', None)
    with pytest.raises(ValueError, match='deposu'):
        verify_fields({'repository': 'example/Old'}, 'example/Current', REPO_ID)


def test_effective_config_rejects_tampered_receipt(project, tmp_path):
    source, cfg, mapping = project
    snapshot = tmp_path / 'original'; snapshot.mkdir()
    (snapshot / cfg.name).write_bytes(cfg.read_bytes())
    proof = bind(source, mapping, resolver=resolve)
    proof['final'] = proof['after']
    assert effective_config(snapshot, proof)['repository_id'] == REPO_ID
    proof['repository_id'] += 1
    with pytest.raises(ValueError, match='kanıtı'):
        effective_config(snapshot, proof)


def test_source_owned_recipe_archives_bound_config_not_original(project, tmp_path, monkeypatch):
    import shutil
    import subprocess
    import zipfile
    from source_windows_recipe import discover, build
    if not shutil.which('git'):
        pytest.skip('Git not installed')
    source, cfg, mapping = project
    original = cfg.read_bytes()
    snapshot = tmp_path / 'original'; snapshot.mkdir()
    (snapshot / cfg.name).write_bytes(original)
    installer = source / 'installer'; installer.mkdir()
    (installer / 'build-windows.ps1').write_text('git archive --format=zip HEAD -o source.zip\n')
    (installer / 'Example.iss').write_text('[Setup]\nAppName=Example\nAppPublisher=Publisher\n'
                                        'AppVersion=1.2.3\nOutputDir=..\\release\n'
                                        'OutputBaseFilename=Example-Setup\n')
    plan = discover(source)
    assert plan is not None
    proof = bind(source, mapping, resolver=resolve)
    monkeypatch.setattr('build_receipt.verify_windows_pe', lambda _: None)
    def runner(cmd, cwd, **kwargs):
        subprocess.run(['git', 'archive', '--format=zip', 'HEAD', '-o', 'source.zip'],
                       cwd=cwd, check=True, capture_output=True, timeout=20)
        with zipfile.ZipFile(cwd / 'source.zip') as archive:
            assert digest(archive.read(cfg.name)) == proof['after']
        target = cwd / plan['artifact']; target.parent.mkdir(); target.write_bytes(b'fake Setup')
    assert build(source, plan, {}, run=runner,
                 tools={'PowerShell': 'powershell.exe', 'Inno Setup': '/inno/ISCC.exe'}).is_file()
    assert (snapshot / cfg.name).read_bytes() == original


def test_visibility_must_be_explicit():
    from release_repository_identity import resolve_id
    with pytest.raises(ValueError, match='görünürlüğü'):
        resolve_id(REPO_ID, which=lambda _: 'gh', run=lambda *a, **k: SimpleNamespace(
            returncode=0, stdout=json.dumps({'id': REPO_ID, 'full_name': 'example/Current'})))
