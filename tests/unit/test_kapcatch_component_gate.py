"""Kapcatch source navigation: mixed technologies are not multiple apps."""
from source_components import application_component_choices, discover_components
from source_inspection_gate import fresh_inspection_verified


def _choices(paths):
    return application_component_choices(paths, discover_components(paths))


def test_kapcatch_style_python_fastapi_desktop_extension_is_one_product():
    paths = ['pyproject.toml', 'desktop/main.py', 'engine/pyproject.toml',
             'api/pyproject.toml', 'web/package.json', 'extension/package.json',
             'extension/manifest.json', 'installer/verify-source.ps1']
    assert _choices(paths) == []
    assert fresh_inspection_verified(error='', component_required=bool(_choices(paths)),
                                     source_mode='github', commit='a' * 40)


def test_installer_owned_multi_technology_windows_product_is_single_target():
    paths = ['installer/build-windows.ps1', 'desktop/package.json',
             'engine/pyproject.toml', 'extension/manifest.json', 'extension/package.json']
    assert _choices(paths) == []


def test_standalone_extension_is_not_windows_choice():
    paths = ['package.json', 'manifest.json', 'extension/package.json',
             'extension/manifest.json']
    # Root extension is handled by the extension catalogue, not Windows.
    assert _choices(['extension/package.json', 'extension/manifest.json']) == []


def test_two_explicit_independent_desktops_still_require_selection():
    paths = ['pyproject.toml', 'apps/a/package.json', 'apps/b/package.json',
             'api/pyproject.toml', 'extension/manifest.json']
    assert _choices(paths) == ['apps/a', 'apps/b']
    assert not fresh_inspection_verified(error='', component_required=True,
                                         source_mode='github', commit='a' * 40)


def test_stale_or_missing_commit_cannot_unlock_source():
    assert not fresh_inspection_verified(error='', component_required=False,
                                         source_mode='github', commit='')
    assert not fresh_inspection_verified(error='GH_TIMEOUT', component_required=False,
                                         source_mode='github', commit='a' * 40)


def test_source_profile_does_not_invent_multiple_apps_from_kapcatch_components():
    from source_profile_core import resolve_card_profile
    files = ['pyproject.toml', 'desktop/main.py', 'api/pyproject.toml',
             'engine/pyproject.toml', 'web/package.json',
             'extension/package.json', 'extension/manifest.json']
    values = {'pyproject.toml':'[project]\nname="Kapcatch"\nversion="1.0.0"\n',
              'api/pyproject.toml':'[project]\nname="api"\n',
              'engine/pyproject.toml':'[project]\nname="engine"\n',
              'web/package.json':'{"name":"web","version":"1.0.0"}',
              'extension/package.json':'{"name":"extension","version":"1.0.0"}',
              'extension/manifest.json':'{"manifest_version":3,"name":"Ext","version":"1.0.0"}'}
    profile = resolve_card_profile(files, lambda path: values[path])
    assert profile['_application_components'] == []


def test_root_product_with_two_separate_apps_remains_ambiguous():
    paths = ['pyproject.toml', 'main.py', 'apps/one/package.json', 'apps/two/package.json']
    assert _choices(paths) == ['apps/one', 'apps/two']


def test_split_python_and_web_manifests_alone_not_multiple_windows_apps():
    paths = ['api/pyproject.toml', 'engine/pyproject.toml', 'web/package.json',
             'extension/package.json', 'extension/manifest.json']
    assert _choices(paths) == []


def test_two_independent_desktop_launchers_require_choice():
    paths = ['desktop-one/pyproject.toml', 'desktop-one/main.py',
             'desktop-two/pyproject.toml', 'desktop-two/main.py']
    assert _choices(paths) == ['desktop-one', 'desktop-two']
