"""Card-only GitHub intake is bounded, generic and does not request release data."""
import base64
import json

import github_repository_preview as preview

SHA = 'a' * 40


def _mock(monkeypatch, files, dirs=()):
    calls = []
    directory = {name: format(i+1, '040x') for i, name in enumerate(dirs)}

    def api(endpoint, **kwargs):
        calls.append(endpoint)
        if endpoint == 'repos/example/project':
            return {'full_name': 'example/project', 'default_branch': 'main'}
        if endpoint.endswith('/commits/main'):
            return {'sha': SHA}
        if endpoint == f'repos/example/project/git/trees/{SHA}':
            return {'tree': [{'path': p, 'type': 'blob'} for p in files if '/' not in p]
                    + [{'path': p, 'type': 'tree', 'sha': sha} for p, sha in directory.items()]}
        for folder, sha in directory.items():
            if endpoint == f'repos/example/project/git/trees/{sha}?recursive=1':
                return {'tree': [{'path': p[len(folder)+1:], 'type': 'blob'}
                                 for p in files if p.startswith(folder + '/')]}
        if endpoint.endswith('/git/trees/' + SHA + '?recursive=1'):
            return {'tree': [{'path': p, 'type': 'blob'} for p in files]}
        if '/contents/' in endpoint:
            name = endpoint.split('/contents/', 1)[1].split('?', 1)[0]
            value = files[name]
            raw = (json.dumps(value) if isinstance(value, dict) else value).encode('utf-8')
            return {'type': 'file', 'encoding': 'base64', 'size': len(raw),
                    'content': base64.b64encode(raw).decode()}
        raise AssertionError(f'unexpected network request: {endpoint}')

    monkeypatch.setattr(preview, '_api', api)
    return calls


def test_card_does_not_request_release_or_recipe_or_ci(monkeypatch):
    calls = _mock(monkeypatch, {
        'pyproject.toml': '[project]\nname="Demo"\nversion="2.4.0"\nauthors=[{name="Example Publisher"}]\n',
        'README.md': 'unrelated',
        '.github/workflows/release.yml': 'name: release',
        'installer/setup.iss': '[Setup]\nAppName=Demo\n',
    }, dirs=('.github', 'installer'))
    result = preview.preview_repository('example/project')
    assert result['version'] == '2.4.0'
    assert not any('/releases/' in c or 'workflows/' in c or 'setup.iss' in c for c in calls)


def test_large_directory_list_limits_tree_requests(monkeypatch):
    files = {'desktop/package.json': {'name': 'desk', 'version': '1.0', 'build': {'productName': 'Desk'}}}
    dirs = ('desktop', 'assets', 'src', 'public', 'services', 'packages', 'config', 'web')
    calls = _mock(monkeypatch, files, dirs)
    result = preview.preview_repository('example/project')
    tree_calls = [c for c in calls if '/git/trees/' in c]
    assert len(tree_calls) <= 3  # root plus at most two bounded subtrees
    assert result['_inventory_partial'] is False


def test_frontend_desktop_identity_without_manual_component(monkeypatch):
    calls = _mock(monkeypatch, {
        'package.json': {'name': 'frontend', 'dependencies': {'next': '^15'}},
        'desktop/package.json': {'version': '1.0.3', 'author': 'publisher',
                                 'devDependencies': {'electron': '^32'},
                                 'build': {'productName': 'Teacher Assistant', 'appId': 'tr.assistant'}},
    }, dirs=('desktop',))
    result = preview.preview_repository('example/project')
    assert (result['name'], result['version'], result['publisher'], result['app_id']) == (
        'Teacher Assistant', '1.0.3', 'publisher', 'tr.assistant')
    assert result['_auto_component'] == 'desktop'
    assert sum('recursive=1' in c and SHA in c for c in calls) == 1
