"""r362: extension components aren't independent Windows packaging targets."""
from pathlib import Path
from github_application_registry import sync_discovered, discovered_kind
from project_registry import load, save_project
from source_components import application_component_choices, discover_components


def test_bundle_owned_by_single_windows_build_recipe_needs_no_component_choice():
    paths = ['installer/build-windows.ps1', 'desktop/package.json',
             'engine/pyproject.toml', 'extension/package.json', 'extension/manifest.json']
    assert application_component_choices(paths, discover_components(paths)) == []


def test_extension_not_a_second_desktop_application():
    paths = ['desktop/package.json', 'extension/package.json', 'extension/manifest.json']
    assert application_component_choices(paths, discover_components(paths)) == ['desktop']


def test_two_real_apps_still_require_a_selection():
    paths = ['apps/one/package.json', 'apps/two/package.json',
             'extension/package.json', 'extension/manifest.json']
    assert application_component_choices(paths, discover_components(paths)) == ['apps/one','apps/two']


def test_extension_repo_topics_classify_catalog_without_losing_windows_apps(tmp_path):
    path = tmp_path/'projects.json'
    rows = [
        {'repository':'me/Kapcatch', 'name':'Kapcatch', 'owned':True, 'private':True,'topics':['desktop-app']},
        {'repository':'me/ClipExtension', 'name':'ClipExtension','owned':True,'private':True,
         'topics':['browser-extension','chrome-extension']},
    ]
    added = sync_discovered(path, rows)
    assert {r['repository']:r['kind'] for r in added} == {
        'me/Kapcatch':'windows', 'me/ClipExtension':'extension'}


def test_existing_unmodified_auto_entry_reclassified_but_manual_choice_preserved(tmp_path):
    path = tmp_path/'projects.json'
    save_project(path, {'id':'gh-me-ext','name':'Ext','repository':'me/ext',
                       'kind':'windows','registration_source':'automatic','source_type':'github'})
    save_project(path, {'id':'manual','name':'Manual','repository':'me/manual',
                       'kind':'windows','registration_source':'manual','source_type':'github'})
    sync_discovered(path, [{'repository':'me/ext','private':True,'owned':True,'topics':['webextension']},
                           {'repository':'me/manual','private':True,'owned':True,'topics':['webextension']}])
    assert {r['id']:r['kind'] for r in load(path)} == {'gh-me-ext':'extension','manual':'windows'}


def test_untagged_repository_not_guessed_from_its_name():
    assert discovered_kind({'repository':'me/browser-extension-test', 'topics':[]}) is None


def test_kind_change_refreshes_shared_catalog_without_new_ids():
    from catalog_refresh_policy import changed_project_catalog
    before = [{'id':'gh-ext','kind':'windows','name':'Ext','enabled':True}]
    after = [{'id':'gh-ext','kind':'extension','name':'Ext','enabled':True}]
    assert changed_project_catalog(before, after)
    assert not changed_project_catalog(after, list(after))
