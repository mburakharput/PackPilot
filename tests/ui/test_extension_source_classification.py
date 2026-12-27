"""r364: source evidence categorizes extension repos, including existing catalog entries."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
import base64
import json
from types import SimpleNamespace

import github_project_catalog as catalog
from github_application_registry import sync_discovered, discovered_kind
from project_registry import load, save_project


def _reply(payload, rc=0):
    return SimpleNamespace(stdout=json.dumps(payload), stderr='', returncode=rc)


def test_real_root_extension_manifest_classifies_without_topic(monkeypatch):
    def fake_invoke(gh, args, timeout):
        assert args == ['api', 'repos/owner/extension/contents/manifest.json']
        content = base64.b64encode(json.dumps({
            'manifest_version': 3, 'name': 'Real Extension', 'version': '1.0.0',
        }).encode()).decode()
        return _reply({'type': 'file', 'encoding': 'base64', 'content': content})
    monkeypatch.setattr(catalog, '_invoke', fake_invoke)
    rows = [{'repository':'owner/extension', 'owned':True, 'private':False, 'topics':[]}]
    assert catalog.enrich_extension_metadata(rows, gh='gh')[0]['source_kind'] == 'extension'
    assert discovered_kind(rows[0]) == 'extension'


def test_nested_extension_does_not_reclassify_desktop_application(monkeypatch):
    monkeypatch.setattr(catalog, '_invoke', lambda *args, **kwargs: _reply({}, rc=1))
    rows = [{'repository':'owner/Kapcatch', 'owned':True, 'private':True, 'topics':[]}]
    catalog.enrich_extension_metadata(rows, gh='gh')
    assert discovered_kind(rows[0]) is None


def test_public_owned_extension_imports_but_public_windows_does_not(tmp_path):
    path = tmp_path / 'projects.json'
    added = sync_discovered(path, [
        {'repository': 'owner/public-extension', 'private':False, 'owned':True,
         'source_kind':'extension'},
        {'repository': 'owner/public-desktop', 'private':False, 'owned':True},
    ])
    assert [(row['repository'], row['kind']) for row in added] == [
        ('owner/public-extension', 'extension')]


def test_existing_auto_windows_kind_is_migrated_without_erasing_project(tmp_path):
    path = tmp_path / 'projects.json'
    save_project(path, {'id':'gh-owner-ext', 'name':'My Extension',
                        'repository':'owner/ext', 'source_type':'github',
                        'kind':'windows', 'registration_source':'automatic',
                        'auto_name':True, 'enabled':True})
    sync_discovered(path, [{'repository':'owner/ext', 'private':True, 'owned':True,
                            'source_kind':'extension'}])
    saved = load(path)
    assert len(saved) == 1
    assert (saved[0]['id'], saved[0]['kind']) == ('gh-owner-ext', 'extension')


def test_explicit_kind_customization_preserved(tmp_path):
    path = tmp_path / 'projects.json'
    save_project(path, {'id':'gh-owner-ext', 'name':'Special', 'repository':'owner/ext',
                        'source_type':'github', 'kind':'windows',
                        'registration_source':'automatic', 'kind_customized':True})
    sync_discovered(path, [{'repository':'owner/ext','private':True,'owned':True,
                            'source_kind':'extension'}])
    assert load(path)[0]['kind'] == 'windows'


def test_invalid_manifest_and_malformed_repo_fail_closed(monkeypatch):
    monkeypatch.setattr(catalog, '_invoke', lambda *args, **kwargs: _reply({
        'type':'file','encoding':'base64','content':base64.b64encode(b'{"name":"ordinary"}').decode()}))
    assert not catalog._root_browser_manifest('gh', 'owner/normal')
    assert not catalog._root_browser_manifest('gh', 'bad/../path')


def test_catalog_ui_paths_use_extension_enrichment():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    assert 'available_repositories(timeout=12, inspect_extensions=True)' in read_window_sources(contract_anchor(__file__))
    assert 'available_repositories(inspect_extensions=True)' in (root / 'src/ui/recovery_panel.py').read_text(encoding='utf8')


def test_old_manually_added_default_windows_entry_migrates_with_root_manifest(tmp_path):
    path = tmp_path / 'projects.json'
    save_project(path, {'id': 'gh-owner-ext', 'name':'Extension', 'repository':'owner/ext',
                        'source_type':'github', 'kind':'windows',
                        'registration_source':'manual', 'added_manually':True})
    sync_discovered(path, [{'repository':'owner/ext','private':True,'owned':True,
                            'source_kind':'extension'}])
    assert load(path)[0]['kind'] == 'extension'
