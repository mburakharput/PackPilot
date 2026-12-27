"""Only the user's private repos enter automatic app membership."""
import json
from types import SimpleNamespace

import github_project_catalog as catalog
from github_application_registry import sync_discovered
from project_registry import load, save_project


def test_catalog_marks_ownership_using_authenticated_identity(monkeypatch):
    monkeypatch.setattr(catalog.shutil, 'which', lambda _: 'gh.exe')
    def runner(cmd, **kwargs):
        if cmd[1:3] == ['auth', 'status']:
            return SimpleNamespace(stdout='')
        if cmd[1:3] == ['api', 'user']:
            return SimpleNamespace(stdout='mburakharput\n')
        return SimpleNamespace(stdout=json.dumps([[{'full_name': 'mburakharput/Private', 'private': True},
                                                  {'full_name': 'community/Private', 'private': True},
                                                  {'full_name': 'community/Public', 'private': False}]]))
    monkeypatch.setattr(catalog.subprocess, 'run', runner)
    rows = catalog.available_repositories()
    assert [(x['repository'], x['owned']) for x in rows] == [
        ('community/Private', False), ('community/Public', False), ('mburakharput/Private', True)]


def test_automatic_import_ignores_community_private_and_public(tmp_path):
    path = tmp_path / 'projects.json'
    rows = [{'repository': 'me/private', 'name': 'Private', 'private': True, 'owned': True},
            {'repository': 'community/private', 'private': True, 'owned': False},
            {'repository': 'community/public', 'private': False, 'owned': False}]
    assert [x['repository'] for x in sync_discovered(path, rows)] == ['me/private']


def test_legacy_auto_community_removed_but_reversible(tmp_path):
    path = tmp_path / 'projects.json'
    save_project(path, {'id': 'gh-community-global-campus-teachers', 'name': 'Global Campus Teachers',
                        'repository': 'community/Global-Campus-Teachers', 'kind': 'windows', 'auto_name': True})
    sync_discovered(path, [{'repository': 'community/Global-Campus-Teachers',
                            'private': False, 'owned': False}])
    assert load(path) == []
    backup = tmp_path / 'projects-before-owned-private-filter.json'
    assert json.loads(backup.read_text(encoding='utf-8'))['projects'][0]['name'] == 'Global Campus Teachers'


def test_explicitly_added_public_or_community_kept(tmp_path):
    path = tmp_path / 'projects.json'
    save_project(path, {'id': 'gh-community-public', 'name': 'Community Custom',
                        'repository': 'community/Public', 'kind': 'windows',
                        'registration_source': 'manual', 'auto_name': True})
    sync_discovered(path, [{'repository': 'community/Public', 'private': False, 'owned': False}])
    assert len(load(path)) == 1


def test_edited_automatic_record_is_retained_when_repository_scope_changes(tmp_path):
    path = tmp_path / 'projects.json'
    save_project(path, {'id': 'gh-owner-demo', 'name': 'Özel Görünen Ad',
                        'repository': 'owner/demo', 'kind': 'windows',
                        'registration_source': 'automatic', 'name_customized': True})
    sync_discovered(path, [{'repository': 'owner/demo', 'private': False, 'owned': True}])
    assert load(path)[0]['name'] == 'Özel Görünen Ad'
