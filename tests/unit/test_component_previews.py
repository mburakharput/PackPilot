"""Read-only component selection must never borrow sibling source metadata."""
import base64
import json
import zipfile
import pytest

import github_repository_preview as github
from source_intelligence_worker import SourceIntelligenceWorker


def _fixture(root):
    for part, name, version in [('desktop', 'Desktop Product', '1.2.3'),
                                ('api', 'API Product', '8.9.0')]:
        target = root / 'apps' / part
        target.mkdir(parents=True)
        (target / 'package.json').write_text(json.dumps({
            'name': name, 'version': version, 'dependencies': {
                'electron' if part == 'desktop' else 'express': '^1.0.0'}}), encoding='utf-8')


def test_worker_local_scoped_and_cache_isolated(tmp_path):
    _fixture(tmp_path)
    with SourceIntelligenceWorker() as worker:
        desktop = worker.submit(tmp_path, component='apps/desktop').result(timeout=10)
        api = worker.submit(tmp_path, component='apps/api').result(timeout=10)
        assert desktop['identity']['name'] == 'Desktop Product'
        assert api['identity']['name'] == 'API Product'
        assert desktop['component_root'] == 'apps/desktop'
        assert 'API Product' not in str(desktop['evidence'])
        assert worker.submit(tmp_path, component='apps/desktop').result(timeout=10)['identity'] == desktop['identity']
        assert worker.submit(tmp_path).result(timeout=10).get('component_root') is None
        with pytest.raises(ValueError):
            worker.submit(tmp_path, component='../apps/api')


def test_worker_zip_scoped(tmp_path):
    source = tmp_path / 'project'
    source.mkdir()
    _fixture(source)
    archive = tmp_path / 'project.zip'
    with zipfile.ZipFile(archive, 'w') as output:
        for path in source.rglob('*'):
            if path.is_file():
                output.write(path, path.relative_to(source).as_posix())
    with SourceIntelligenceWorker() as worker:
        selected = worker.submit(archive, kind='zip', component='apps/api').result(timeout=10)
        assert selected['identity']['name'] == 'API Product'
        assert selected['component_root'] == 'apps/api'


def test_github_component_scoped_same_commit(monkeypatch):
    sha = 'b' * 40
    manifests = {
        'apps/desktop/package.json': {'name': 'Desktop Product', 'version': '1.2.3', 'dependencies': {'electron': '^35'}},
        'apps/api/package.json': {'name': 'API Product', 'version': '8.9.0', 'dependencies': {'express': '^5'}},
    }
    requested = []

    def fake_api(endpoint, **kwargs):
        requested.append(endpoint)
        if endpoint == 'repos/u/multi':
            return {'full_name': 'u/multi', 'default_branch': 'main', 'private': True}
        if endpoint == 'repos/u/multi/commits/main':
            return {'sha': sha}
        if endpoint == 'repos/u/multi/git/trees/' + sha + '?recursive=1':
            return {'truncated': False, 'tree': [
                {'path': path, 'type': 'blob', 'mode': '100644'} for path in manifests]}
        for path, value in manifests.items():
            if endpoint == f'repos/u/multi/contents/{path}?ref={sha}':
                return {'type': 'file', 'encoding': 'base64',
                        'content': base64.b64encode(json.dumps(value).encode()).decode()}
        raise AssertionError(endpoint)

    monkeypatch.setattr(github, '_api', fake_api)
    preview = github.preview_repository('u/multi', component='apps/desktop')
    assert preview['name'] == 'Desktop Product'
    assert preview['version'] == '1.2.3'
    assert preview['_component_root'] == 'apps/desktop'
    assert preview['commit_sha'] == sha
    assert preview['verified'] is False
    assert preview['_source_intelligence']['execution_authorized'] is False
    assert all('apps/api/contents' not in endpoint for endpoint in requested)
    assert not any('contents/apps/api' in endpoint for endpoint in requested)
    with pytest.raises(ValueError):
        github.preview_repository('u/multi', component='../apps/api')
