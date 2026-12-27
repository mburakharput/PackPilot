import base64
import json
import pytest
from tests.helpers.legacy_card_expectations import legacy_card
from github_repository_preview import preview_repository
import github_repository_preview as module


def test_next_electron_identity_from_declarative_files():
    files = {'package.json', 'pilotage-package.json', 'desktop/assets/app.ico'}
    data = {
        'package.json': {'name': 'OgretmenAsistani', 'version': '1.0.3', 'author': 'mburakharput',
                         'dependencies': {'next': '1'}, 'devDependencies': {'electron': '1'}},
        'pilotage-package.json': {'display_name': 'Öğretmen Asistanı',
                                  'app_id': 'tr.ogretmenasistani.desktop',
                                  'icon': 'desktop/assets/app.ico'},
    }
    result = legacy_card('mburakharput/teacher', files, data.__getitem__)
    assert result['name'] == 'Öğretmen Asistanı'
    assert result['version'] == '1.0.3'
    assert result['technology'] == 'Next.js + Electron'
    assert result['icon'] == 'desktop/assets/app.ico'
    assert result['app_id'] == 'tr.ogretmenasistani.desktop'


def test_unknown_repository_never_invents_version_or_technology():
    result = legacy_card('myuser/Empty', set(), lambda name: {})
    assert result['name'] == 'Empty'
    assert result['version'] == ''
    assert result['technology'] == 'Belirlenemedi'


def test_icon_outside_tree_is_not_trusted():
    result = legacy_card('me/example', {'pilotage-package.json'},
                                  lambda _: {'icon': '../private.key'})
    assert result['icon'] == ''


def test_source_metadata_read_only_and_bound_to_commit(monkeypatch):
    sha = 'a' * 40
    manifests = {'package.json': {'name': 'nice-app', 'version': '2.1.0',
                                  'dependencies': {'next': '^15'}}}
    def fake_api(endpoint, **kwargs):
        if endpoint == 'repos/u/example':
            return {'full_name': 'u/example', 'default_branch': 'main', 'private': True}
        if endpoint == 'repos/u/example/commits/main':
            return {'sha': sha}
        if endpoint == 'repos/u/example/git/trees/' + sha + '?recursive=1':
            return {'truncated': False, 'tree': [{'path': 'package.json', 'type': 'blob'}]}
        if endpoint == 'repos/u/example/contents/package.json?ref=' + sha:
            return {'type': 'file', 'encoding': 'base64',
                    'content': base64.b64encode(json.dumps(manifests['package.json']).encode()).decode()}
        raise AssertionError(endpoint)
    monkeypatch.setattr(module, '_api', fake_api)
    info = preview_repository('u/example')
    assert info['version'] == '2.1.0'
    assert info['technology'] == 'Next.js'
    assert info['commit_sha'] == sha
    assert info['private'] is True
    assert info['verified'] is False


def test_truncated_tree_rejected(monkeypatch):
    sha = 'a' * 40
    monkeypatch.setattr(module, '_api', lambda ep, **kw: (
        {'full_name':'u/repo', 'default_branch':'main'} if ep == 'repos/u/repo' else
        {'sha': sha} if '/commits/' in ep else {'truncated': True, 'tree': []}))
    with pytest.raises(ValueError, match='eksik'):
        preview_repository('u/repo')


def test_no_silent_cross_repo_metadata(monkeypatch):
    monkeypatch.setattr(module, '_api', lambda ep, **kw: {'full_name':'other/repo'})
    with pytest.raises(ValueError, match='kimliği'):
        preview_repository('u/repo')


def test_python_pyproject_version():
    result = legacy_card('me/PythonApp', {'pyproject.toml'},
                                  lambda name: {'project': {'name':'python-app','version':'0.7.2'}})
    assert result['name'] == 'python-app'
    assert result['version'] == '0.7.2'
    assert result['technology'] == 'Python'
