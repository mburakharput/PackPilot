"""r360: deleted output preferences, passive startup and multi-component routing."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_release_sources, read_window_sources
import ast
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
import output_paths

ROOT = Path(__file__).resolve().parents[2]


def test_deleted_saved_output_is_not_required_for_startup(tmp_path, monkeypatch):
    prefs = tmp_path / 'build-output.json'
    destination = tmp_path / 'output'; destination.mkdir()
    monkeypatch.setattr(output_paths, 'OUTPUT_PREFERENCES', prefs)
    output_paths.save_output_root(destination)
    destination.rmdir()
    assert output_paths.startup_output_root() is None
    assert output_paths.configured_output_root() is None
    assert output_paths.default_output('packpilot') == output_paths.desktop_path() / 'Package-Pilotage-Ciktilar' / 'packpilot'
    assert json.loads(prefs.read_text('utf-8'))['directory'] == str(destination)


def test_malformed_output_setting_is_only_tolerated_during_ui_construction(tmp_path, monkeypatch):
    prefs = tmp_path / 'build-output.json'
    prefs.write_text('{wrong', encoding='utf-8')
    monkeypatch.setattr(output_paths, 'OUTPUT_PREFERENCES', prefs)
    assert output_paths.startup_output_root() is None
    with pytest.raises(ValueError):
        output_paths.configured_output_root()
    with pytest.raises(ValueError):
        output_paths.default_output('packpilot')


def test_linked_output_is_not_silently_trusted(tmp_path, monkeypatch):
    actual = tmp_path / 'actual'; actual.mkdir()
    link = tmp_path / 'link'
    try:
        link.symlink_to(actual, target_is_directory=True)
    except (NotImplementedError, OSError):
        pytest.skip('No symlink permission')
    prefs = tmp_path / 'p.json'
    prefs.write_text(json.dumps({'schema': 1, 'directory': str(link)}), encoding='utf-8')
    monkeypatch.setattr(output_paths, 'OUTPUT_PREFERENCES', prefs)
    assert output_paths.startup_output_root() is None
    with pytest.raises(ValueError):
        output_paths.configured_output_root()


def test_deleted_old_package_profile_output_not_restored_as_valid(tmp_path, monkeypatch):
    pytest.importorskip('PySide6')
    from package_customization_panel import load
    monkeypatch.setattr(output_paths, 'OUTPUT_PREFERENCES', tmp_path / 'missing.json')
    host = SimpleNamespace(
        config={'package_profiles': {'packpilot': {'output': str(tmp_path / 'gone')}}},
        _expert_profile_context=lambda: ('packpilot', 'github', 'example/packpilot'),
        selected_source_component=lambda: None, selected_application_id=lambda: 'packpilot')
    assert load(host)['output'] == ''


def test_no_network_repository_refresh_while_initializing_release_panel():
    text = read_release_sources(contract_anchor(__file__))
    tree = ast.parse(text)
    clazz = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ReleaseCenterPanel')
    init = next(n for n in clazz.body if isinstance(n, ast.FunctionDef) and n.name == '__init__')
    calls = [n for n in ast.walk(init) if isinstance(n, ast.Call)
             and isinstance(n.func, ast.Attribute) and n.func.attr == '_refresh_github_repositories']
    assert not calls
    assert '_refresh_github_repositories' in text  # still available on demand


def test_automatic_does_not_navigate_expert_when_inspection_is_ambiguous():
    text = read_window_sources(contract_anchor(__file__))
    tree = ast.parse(text)
    owners = [c for c in tree.body if isinstance(c, ast.ClassDef) and c.name in ('ExpertSourceMixin', 'AutomaticModeMixin', 'MainWindow')]
    for name in ('_expert_execution_ready', '_automatic_source_ready'):
        fn = next(n for clazz in owners for n in clazz.body if isinstance(n, ast.FunctionDef) and n.name == name)
        navigations = [n for n in ast.walk(fn) if isinstance(n, ast.Call)
                       and isinstance(n.func, ast.Attribute) and n.func.attr == '_open_expert_section']
        assert not navigations, name


def test_component_choice_visible_only_if_real_independent_app_ambiguity():
    text = (ROOT / 'src/packaging/expert_profile_actions.py').read_text('utf-8')
    assert 'chooser.setVisible(bool(getattr(self, \'_source_component_required\', False)' in text
    assert 'and len(paths) > 1' in text
    assert 'self._expert_source_checked_commit = self._expert_source_commit' in text


def test_existing_close_protocol_keeps_write_jobs_safe():
    main = read_window_sources(contract_anchor(__file__))
    assert "active_close_blockers(self, include_operation=False, include_inspections=False)" in main
    assert 'if self.thread is not None and self.thread.isRunning():' in main
    assert 'self._close_retry_timer.stop()' in main
