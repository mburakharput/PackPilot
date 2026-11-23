"""GitHub source inventory is staged, commit-pinned and technology agnostic."""
import base64
import json

import github_repository_preview as github


def _fake_repo(monkeypatch, files, *, root_dirs=None, blobs_in_root=None):
    sha = 'a' * 40
    root_dirs = root_dirs or {}
    blobs_in_root = blobs_in_root if blobs_in_root is not None else [p for p in files if '/' not in p]
    calls = []

    def api(endpoint, **kwargs):
        calls.append(endpoint)
        if endpoint == 'repos/example/project':
            return {'full_name': 'example/project', 'default_branch': 'main'}
        if endpoint == 'repos/example/project/commits/main':
            return {'sha': sha}
        if endpoint == f'repos/example/project/git/trees/{sha}':
            return {'tree': ([{'path': p, 'type': 'blob', 'mode': '100644'} for p in blobs_in_root]
                             + [{'path': p, 'type': 'tree', 'sha': value} for p, value in root_dirs.items()])}
        for folder, tree_sha in root_dirs.items():
            if endpoint == f'repos/example/project/git/trees/{tree_sha}?recursive=1':
                return {'tree': [{'path': p[len(folder) + 1:], 'type': 'blob', 'mode': '100644'}
                                 for p in files if p.startswith(folder + '/')]}
        if endpoint == f'repos/example/project/git/trees/{sha}?recursive=1':
            return {'tree': [{'path': p, 'type': 'blob', 'mode': '100644'} for p in files]}
        if endpoint.startswith('repos/example/project/contents/'):
            path = endpoint.split('/contents/', 1)[1].split('?', 1)[0]
            content = files[path]
            payload = content.encode() if isinstance(content, str) else json.dumps(content).encode()
            return {'type': 'file', 'size': len(payload), 'encoding': 'base64',
                    'content': base64.b64encode(payload).decode()}
        if endpoint.endswith('/releases/latest'):
            return {}
        raise AssertionError(endpoint)

    monkeypatch.setattr(github, '_api', api)
    return calls, sha


def test_staged_discovery_avoids_whole_tree_and_dependency_directory(monkeypatch):
    files = {'package.json': {'dependencies': {'next': '^15'}},
             'desktop/package.json': {'version': '1.0.3', 'author': 'publisher',
                                      'devDependencies': {'electron': '^32'},
                                      'build': {'productName': 'Teacher Assistant', 'appId': 'tr.assistant'}},
             'desktop/assets/app.ico': 'not an icon',
             'node_modules/vendor/package.json': {'name': 'incorrect'}}
    calls, sha = _fake_repo(monkeypatch, files, root_dirs={'desktop': 'b' * 40,
                                                          'node_modules': 'c' * 40})
    result = github.preview_repository('example/project')
    assert result['name'] == 'Teacher Assistant'
    assert result['version'] == '1.0.3'
    assert result['_auto_component'] == 'desktop'
    assert sum('/git/trees/' + sha + '?recursive=1' in call for call in calls) == 1
    assert not any('node_modules' in call for call in calls)
    assert result['_inventory_partial'] is False


def test_all_families_use_same_root_reader_without_recursive_scan(monkeypatch):
    from source_intelligence import inspect_local_identity
    files = {'pyproject.toml': '[project]\nname="sample"\nversion="3.4.5"\n'}
    calls, sha = _fake_repo(monkeypatch, files)
    result = github.preview_repository('example/project')
    assert result['_source_intelligence']['identity']['version'] == '3.4.5'
    assert result['version'] == '3.4.5'
    assert sum('recursive=1' in call for call in calls) == 1


def test_unknown_directory_layout_falls_back_to_complete_tree(monkeypatch):
    files = {'unusual-folder/Cargo.toml': '[package]\nname="unusual"\nversion="1.2.3"\n'}
    calls, sha = _fake_repo(monkeypatch, files, root_dirs={'unusual-folder': 'b' * 40})
    result = github.preview_repository('example/project')
    assert result['_source_intelligence']['identity']['name'] == 'unusual'
    assert f'repos/example/project/git/trees/{sha}?recursive=1' in calls
    assert result['_inventory_partial'] is False


def test_unknown_sibling_is_not_falsely_claimed_as_a_full_inventory(monkeypatch):
    files = {'package.json': {'name': 'root-app'}, 'unusual-folder/Cargo.toml': '[package]\nname="other"\n'}
    calls, sha = _fake_repo(monkeypatch, files, root_dirs={'unusual-folder': 'b' * 40})
    result = github.preview_repository('example/project')
    assert result['_inventory_partial'] is False
    assert sum('recursive=1' in call for call in calls) == 1


def test_explicit_component_under_unknown_parent_is_scanned(monkeypatch):
    files = {'unusual-folder/myapp/package.json': {'name': 'special', 'version': '9.0.0'}}
    calls, sha = _fake_repo(monkeypatch, files, root_dirs={'unusual-folder': 'b' * 40})
    result = github.preview_repository('example/project', component='unusual-folder/myapp')
    assert result['name'] == 'special'
    assert result['_component_root'] == 'unusual-folder/myapp'
    assert f'repos/example/project/git/trees/{sha}?recursive=1' in calls


def test_truncated_subtree_does_not_return_false_complete_result(monkeypatch):
    sha = 'a' * 40
    def api(endpoint, **kwargs):
        if endpoint == 'repos/example/project':
            return {'full_name': 'example/project', 'default_branch': 'main'}
        if endpoint.endswith('/commits/main'):
            return {'sha': sha}
        if endpoint.endswith('/git/trees/' + sha):
            return {'tree': [{'path': 'desktop', 'type': 'tree', 'sha': 'b' * 40}]}
        if endpoint.endswith('/git/trees/' + 'b' * 40 + '?recursive=1'):
            return {'truncated': True, 'tree': []}
        if endpoint.endswith('/git/trees/' + sha + '?recursive=1'):
            return {'truncated': True, 'tree': []}
        raise AssertionError(endpoint)
    monkeypatch.setattr(github, '_api', api)
    import pytest
    with pytest.raises(ValueError, match='eksik'):
        github.preview_repository('example/project')
