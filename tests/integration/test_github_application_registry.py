"""R156: GitHub is the source of application membership, not compiled catalog."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_release_sources
import json
from pathlib import Path

from github_application_registry import (sync_discovered, set_hidden, hidden_repositories,
                                         migrate_saved_profiles)
from project_registry import load, save_project, remove_project


def test_new_and_existing_repositories_share_same_registry(tmp_path):
    registry = tmp_path / 'projects.json'
    save_project(registry, {'id': 'packpilot', 'name': 'PackPilot',
                            'repository': 'mburakharput/PackPilot', 'kind': 'windows'})
    repos = [{'name': 'PackPilot', 'repository': 'mburakharput/PackPilot', 'private': True},
             {'name': 'Kapcatch', 'repository': 'mburakharput/Kapcatch', 'private': True},
             {'name': 'Kapcatch', 'repository': 'mburakharput/Kapcatch', 'private': True}]
    added = sync_discovered(registry, repos)
    assert [p['name'] for p in added] == ['Kapcatch']
    assert len(load(registry)) == 2
    assert sync_discovered(registry, repos) == []
    assert load(registry)[0]['id'] == 'packpilot'


def test_remove_is_not_undone_by_next_sync(tmp_path):
    registry = tmp_path / 'projects.json'
    repo = {'name': 'Kapcatch', 'repository': 'mburakharput/Kapcatch', 'private': True}
    added = sync_discovered(registry, [repo])
    remove_project(registry, added[0]['id'])
    set_hidden(registry, repo['repository'])
    assert sync_discovered(registry, [repo]) == []
    assert load(registry) == []
    assert 'mburakharput/kapcatch' in hidden_repositories(registry)
    set_hidden(registry, repo['repository'], False)
    assert len(sync_discovered(registry, [repo])) == 1


def test_legacy_profile_ids_do_not_create_preloaded_applications(tmp_path):
    registry = tmp_path / 'projects.json'
    config = {'saved_project_profiles': ['packpilot', 'rundows']}
    assert migrate_saved_profiles(registry, config)
    assert load(registry) == []
    assert not migrate_saved_profiles(registry, config)
    assert load(registry) == []


def test_fresh_config_not_populated_with_hardcoded_catalog(tmp_path):
    registry = tmp_path / 'projects.json'
    config = {}
    assert migrate_saved_profiles(registry, config)
    assert load(registry) == []


def test_no_silent_deletion_or_user_overwrite(tmp_path):
    registry = tmp_path / 'projects.json'
    added = sync_discovered(registry, [{'name': 'Kapcatch', 'repository': 'mburakharput/Kapcatch', 'private': True}])
    project = {**added[0], 'name': 'Kendi Adım', 'source_facts': {'version': '0.3.0'}}
    save_project(registry, project, replace=True)
    assert sync_discovered(registry, []) == []
    assert load(registry)[0]['name'] == 'Kendi Adım'
    assert load(registry)[0]['source_facts']['version'] == '0.3.0'


def test_builtin_id_can_be_edited_like_any_other(tmp_path):
    registry = tmp_path / 'projects.json'
    save_project(registry, {'id': 'packpilot', 'name': 'PackPilot',
                            'repository': 'mburakharput/PackPilot', 'kind': 'windows'})
    save_project(registry, {'id': 'packpilot', 'name': 'PackPilot',
                            'repository': 'mburakharput/NewPackPilot', 'kind': 'windows'}, replace=True)
    assert load(registry)[0]['repository'] == 'mburakharput/NewPackPilot'


def test_no_source_embedded_application_catalog():
    from catalog import APPLICATIONS, CATEGORIES, VERIFIED_BUILD
    from github_sync import REPOSITORIES, repositories
    assert APPLICATIONS == {}
    assert all(not items for items in CATEGORIES.values())
    assert VERIFIED_BUILD == set()
    # The compatibility map may be populated from the user's saved registry
    # at import time; only a compiled-in repository catalog is forbidden.
    assert REPOSITORIES == repositories()


def test_auto_sync_only_private_repositories(tmp_path):
    registry = tmp_path / 'projects.json'
    items = [
        {'name': 'PrivateApp', 'repository': 'owner/private-app', 'private': True},
        {'name': 'PublicApp', 'repository': 'owner/public-app', 'private': False},
        {'name': 'UnknownApp', 'repository': 'owner/unknown-app'},
    ]
    assert [p['repository'] for p in sync_discovered(registry, items)] == ['owner/private-app']
    assert [p['repository'] for p in load(registry)] == ['owner/private-app']
    # An explicitly selected public repo may still be added and must survive
    # future private-only synchronization without an overwrite or deletion.
    save_project(registry, {'id': 'manually-added-public', 'name': 'PublicApp',
                            'repository': 'owner/public-app', 'source_type': 'github',
                            'kind': 'windows'})
    assert sync_discovered(registry, items) == []
    assert {p['repository'] for p in load(registry)} == {
        'owner/private-app', 'owner/public-app'}


def test_public_repositories_remain_visible_in_explicit_picker():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[2] / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    assert "candidates = [p for p in repos if p['repository'].casefold() not in stored]" in source
    assert "' · Özel' if repo['private'] else ' · Herkese açık'" in source
    release = read_release_sources(contract_anchor(__file__))
    assert "' · Özel' if item.get('private') else ' · Herkese açık'" in release
