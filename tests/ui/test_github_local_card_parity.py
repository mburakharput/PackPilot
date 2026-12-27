"""GitHub/local metadata parity without downloading a repository or running code."""
import base64
import json
from pathlib import Path
from zipfile import ZipFile

import github_repository_preview as github
from expert_project_profile import inspect_profile

SHA = 'a' * 40


def fake_github(monkeypatch, files):
    calls = []

    def request(endpoint, **kwargs):
        calls.append(endpoint)
        if endpoint == 'repos/example/product':
            return {'full_name': 'example/product', 'default_branch': 'main'}
        if '/commits/' in endpoint:
            return {'sha': SHA}
        if '/git/trees/' in endpoint:
            # The recursive API is the sole inventory call. The tree contains
            # files from every directory, not only a guessed desktop folder.
            return {'tree': [{'path': name, 'type': 'blob', 'mode': '100644'} for name in files]}
        if '/contents/' in endpoint:
            name = endpoint.split('/contents/', 1)[1].split('?ref=', 1)[0]
            content = files[name]
            raw = content if isinstance(content, bytes) else content.encode('utf-8')
            return {'type': 'file', 'encoding': 'base64', 'size': len(raw),
                    'content': base64.b64encode(raw).decode()}
        raise AssertionError(endpoint)

    monkeypatch.setattr(github, '_api', request)
    return calls


def _local_and_remote(tmp_path, monkeypatch, files):
    local = tmp_path / 'local'
    local.mkdir()
    archive = tmp_path / 'local.zip'
    with ZipFile(archive, 'w') as z:
        for name, content in files.items():
            file = local / name
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(content if isinstance(content, bytes) else content.encode('utf-8'))
            z.writestr(name, content)
    calls = fake_github(monkeypatch, files)
    remote = inspect_profile('example/product', mode='github')
    local_profile = inspect_profile(local)
    zip_profile = inspect_profile(archive)
    return local_profile, zip_profile, remote, calls


def test_video_style_package_info_version_is_shared(tmp_path, monkeypatch):
    files = {
        'PACKAGE_INFO.json': json.dumps({'name': 'Video Rip Studio', 'version': '0.3.1'}),
        'requirements.txt': 'PySide6==6.8.0\n',
        'main.py': 'print("safe fixture")\n',
        'assets/app.ico': b'\x00\x00\x01\x00' + b'\x00' * 24,
    }
    local, archive, remote, calls = _local_and_remote(tmp_path, monkeypatch, files)
    assert local['version'] == archive['version'] == remote['version'] == '0.3.1'
    assert archive['name'] == remote['name'] == 'Video Rip Studio'
    assert len([c for c in calls if '/git/trees/' in c]) == 1
    assert not any('/releases/' in c for c in calls)


def test_root_pyproject_does_not_trigger_setup_download(tmp_path, monkeypatch):
    files = {
        'pyproject.toml': '[project]\nname="video-studio"\nversion="0.3.1"\nauthors=[{name="Publisher"}]\n',
        'installer/setup.iss': '[Setup]\nAppVersion=9.9.9\n',
    }
    local, archive, remote, calls = _local_and_remote(tmp_path, monkeypatch, files)
    assert remote['version'] == archive['version'] == local['version'] == '0.3.1'
    assert not any('/contents/installer/setup.iss' in call for call in calls)


def test_root_version_txt_survives_light_card(tmp_path, monkeypatch):
    files = {'pyproject.toml': '[project]\nname="sample"\n', 'VERSION.txt': '1.8.2\n'}
    local, archive, remote, _ = _local_and_remote(tmp_path, monkeypatch, files)
    assert remote['version'] == archive['version'] == local['version'] == '1.8.2'


def test_remote_manifest_in_unusual_folder_is_not_skipped(monkeypatch):
    calls = fake_github(monkeypatch, {
        'service-a/Cargo.toml': '[package]\nname="example-app"\nversion="3.2.1"\n',
        'unusual-directory/pyproject.toml': '[project]\nname="some-app"\nversion="7.4.0"\n',
        'docs/readme.md': 'Docs',
    })
    result = github.preview_repository('example/product', component='unusual-directory')
    assert result['version'] == '7.4.0'
    assert result['_inventory_partial'] is False
    assert len([c for c in calls if '/git/trees/' in c]) == 1


def test_large_monorepo_never_downloads_every_manifest(monkeypatch):
    files = {'package.json': json.dumps({'name': 'root-product', 'version': '5.1.0'})}
    for i in range(180):
        files[f'packages/dependency{i:03d}/package.json'] = json.dumps(
            {'name': f'library-{i}', 'version': '0.0.1'})
    calls = fake_github(monkeypatch, files)
    result = github.preview_repository('example/product')
    assert result['version'] == '5.1.0'
    assert not result.get('_auto_component')
    assert len([c for c in calls if '/git/trees/' in c]) == 1
    assert result['_card_metadata_bytes'] <= github.CARD_METADATA_BYTE_BUDGET
