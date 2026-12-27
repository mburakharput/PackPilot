"""Selected source identity, review gates and isolated preparation; no builds."""
import json
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from expert_project_profile import inspect_profile
from source_components import component_directory, discover_components, validate_component
from source_intelligence import inspect_local_identity, inspect_component_identity


def fixture_project(root):
    for folder, name, version in [('desktop', 'Desktop Product', '1.2.3'), ('api', 'API Product', '8.9.0')]:
        target = root / 'apps' / folder
        target.mkdir(parents=True)
        (target / 'package.json').write_text(json.dumps({'name': name, 'version': version,
            'author': 'Studio ' + folder, 'dependencies': {'electron' if folder == 'desktop' else 'express': '^1'}}), encoding='utf-8')
        (target / 'build-windows.ps1').write_text('param([string]$Version = "' + version + '")\n', encoding='utf-8')
    return root


def test_local_selected_profile_and_copy_have_no_sibling(tmp_path):
    root = fixture_project(tmp_path / 'project')
    assert inspect_local_identity(root)['components'] == ['apps/api', 'apps/desktop']
    profile = inspect_profile(root, component='apps/desktop')
    assert profile['name'] == 'Desktop Product'
    assert profile['version'] == '1.2.3'
    assert profile['_version_editable'] is True
    assert profile['_source_intelligence']['execution_authorized'] is False
    assert 'API Product' not in str(profile)
    claims = profile['_source_intelligence']['capabilities']['groups']
    assert all(item['component'] == 'apps/desktop' for rows in claims.values() for item in rows)
    from local_source_prepare import copy_project
    output = tmp_path / 'prepared'
    copy_project(component_directory(root, 'apps/desktop'), output)
    assert json.loads((output / 'package.json').read_text())['name'] == 'Desktop Product'
    assert not (output / 'apps').exists()


@pytest.mark.parametrize('slash', ['/', '\\'])
def test_zip_selected_profile_preserves_recipe_and_identity(tmp_path, slash):
    root = fixture_project(tmp_path / 'project')
    path = tmp_path / 'project.zip'
    with ZipFile(path, 'w') as archive:
        for item in root.rglob('*'):
            if item.is_file():
                archive.write(item, ('wrapper/' + item.relative_to(root).as_posix()).replace('/', slash))
    from source_intelligence import inspect_zip_identity
    choices = inspect_zip_identity(path)['components']
    selected = next(component for component in choices if component.endswith('api'))
    profile = inspect_profile(path, component=selected)
    assert profile['name'] == 'API Product'
    assert profile['version'] == '8.9.0'
    assert profile['_version_editable'] is True
    assert profile['recipe'] == 'build-windows.ps1'
    assert 'Desktop Product' not in str(profile)


def test_parent_selection_cannot_silently_package_children(tmp_path):
    root = fixture_project(tmp_path / 'project')
    (root / 'package.json').write_text('{"name":"Workspace"}')
    with pytest.raises(ValueError, match='birden fazla proje'):
        component_directory(root, '.')
    files = {'package.json': {'name': 'Workspace'}, 'apps/api/package.json': {'name': 'API'}}
    with pytest.raises(ValueError, match='birden fazla proje'):
        inspect_component_identity(files, files.__getitem__, '.')


@pytest.mark.parametrize('value', ['../api', 'a/../api', '/api', 'C:/api', 'a//b', 'a/./b', 'a\\b', '', 'a\x00b'])
def test_invalid_component_paths_fail_closed(value):
    with pytest.raises(ValueError):
        validate_component(value)


def test_component_discovery_excludes_generated_dependencies():
    assert discover_components(['apps/one/package.json', 'node_modules/x/package.json',
                                'tests/fixture/pyproject.toml', 'apps/two/project.csproj']) == ['apps/one', 'apps/two']


def test_context_change_discards_selection_and_preferences_are_isolated(tmp_path):
    from expert_profile_actions import ExpertProfileActionsMixin
    from package_customization_panel import _app_id
    source = fixture_project(tmp_path / 'project')
    context = ('catalog-app', 'computer', str(source))
    host = SimpleNamespace(_source_component_selection=(context, 'apps/desktop'),
                           _expert_profile_context=lambda: context, selected_application_id=lambda: 'catalog-app')
    host.selected_source_component = lambda: ExpertProfileActionsMixin.selected_source_component(host)
    desktop = _app_id(host)
    host._source_component_selection = (context, 'apps/api')
    assert _app_id(host) != desktop
    host._expert_profile_context = lambda: ('another-app', 'computer', str(source))
    assert host.selected_source_component() is None


def test_ambiguous_source_cannot_execute_even_with_stale_good_profile(monkeypatch):
    import main
    host = SimpleNamespace(thread=None, _expert_profile_context=lambda: ('app', 'computer', 'source'),
        _expert_profile_key=('app', 'computer', 'source'), _source_component_required=True)
    warnings = []
    monkeypatch.setattr(main.QMessageBox, 'warning', lambda *args: warnings.append(args))
    assert main.MainWindow._expert_execution_ready(host) is False
    assert warnings


def test_stale_callback_cannot_change_current_selection():
    from expert_profile_actions import ExpertProfileActionsMixin
    host = SimpleNamespace(_profile_inspection_id=2, _expert_profile_context=lambda: ('app', 'github', 'u/repo'))
    ExpertProfileActionsMixin._on_profile_inspected(host, 1, ('app', 'github', 'u/repo'), {}, None)
    assert not hasattr(host, '_source_component_choices')
