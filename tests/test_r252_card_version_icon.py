"""Regression: card versions and component-root icon paths survive GitHub preview."""
import base64
import json
from urllib.parse import unquote
import github_repository_preview as gh

SHA = 'a' * 40
ICO = b'\x00\x00\x01\x00' + b'\x00' * 24


def fake_api(monkeypatch, files):
    calls = []
    def request(endpoint, **kwargs):
        calls.append(endpoint)
        if endpoint == 'repos/example/product':
            return {'full_name': 'example/product', 'default_branch': 'main'}
        if '/commits/' in endpoint:
            return {'sha': SHA}
        if '/git/trees/' in endpoint:
            return {'tree': [{'path': p, 'type': 'blob'} for p in files]}
        if '/contents/' in endpoint:
            name = unquote(endpoint.split('/contents/', 1)[1].split('?', 1)[0])
            obj = files[name]
            raw = obj if isinstance(obj, bytes) else (json.dumps(obj).encode() if isinstance(obj, dict) else obj.encode())
            return {'type': 'file', 'encoding': 'base64', 'size': len(raw),
                    'content': base64.b64encode(raw).decode()}
        raise AssertionError(endpoint)
    monkeypatch.setattr(gh, '_api', request)
    return calls


def test_desktop_version_and_icon_use_selected_component(monkeypatch):
    calls = fake_api(monkeypatch, {
        'package.json': {'dependencies': {'next': '^15'}, 'version': '9.0.0'},
        'desktop/package.json': {'version': '1.0.3', 'author': 'author',
                                 'devDependencies': {'electron': '32'},
                                 'build': {'productName': 'Teacher Assistant',
                                           'appId': 'tr.assistant', 'win': {'icon': 'assets/app.ico'}}},
        'desktop/assets/app.ico': ICO,
    })
    data = gh.preview_repository('example/product', include_icon=True)
    assert data['name'] == 'Teacher Assistant'
    assert data['version'] == '1.0.3'  # not frontend's version
    assert data['icon'] == 'desktop/assets/app.ico'
    assert data['_icon_bytes'] == ICO
    assert sum('/contents/desktop/assets/app.ico?' in call for call in calls) == 1


def test_root_version_with_many_other_manifests(monkeypatch):
    files = {'package.json': {'name': 'demo', 'version': '4.5.6'}}
    for i in range(23):
        files[f'project{i:02d}.csproj'] = '<Project></Project>'
    fake_api(monkeypatch, files)
    data = gh.preview_repository('example/product')
    assert data['version'] == '4.5.6'


def test_component_missing_icon_does_not_steal_sibling(monkeypatch):
    fake_api(monkeypatch, {
        'apps/a/package.json': {'name': 'A', 'version': '1.0'},
        'apps/b/package.json': {'name': 'B', 'version': '2.0',
                                'build': {'win': {'icon': 'assets/app.ico'}}},
        'apps/b/assets/app.ico': ICO,
    })
    data = gh.preview_repository('example/product', component='apps/a', include_icon=True)
    assert data['version'] == '1.0'
    assert data.get('_icon_bytes') is None
    assert not data.get('icon')
