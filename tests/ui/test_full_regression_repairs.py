"""Source-level regression checks for r392, runnable without a Qt runtime."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _method(name):
    tree = ast.parse(read_window_sources(contract_anchor(__file__)))
    owners = [c for c in tree.body if isinstance(c, ast.ClassDef)
              and c.name in ('AutomaticModeMixin', 'MainWindow', 'ExpertSourceMixin', 'SettingsGithubMixin')]
    return next(item for cls in owners for item in cls.body if isinstance(item, ast.FunctionDef)
                and item.name == name)


def test_async_source_ready_does_not_open_modal_version_prompt():
    code = ast.dump(_method('_automatic_source_ready'), include_attributes=False)
    assert 'QInputDialog' not in code
    assert 'automatic_version_input' in code
    assert 'automatic_stages' in code


def test_failed_progress_keeps_explicit_failed_status():
    code = ast.dump(_method('_set_stage_percentage'), include_attributes=False)
    assert 'Tamamlanamadı' in code
    assert 'progressState' in code
    assert 'failed' in code


def test_release_safety_still_requires_previous_release_and_windows_evidence():
    source = (ROOT / 'src/ui/release_preparation_dialog.py').read_text(encoding='utf-8')
    assert 'not check_update_available(host, package, context)' in source
    assert 'publication_windows_test_args(host, context, typed)' in source
    assert "'--approval', typed" in source


def test_live_patch_execution_remains_unauthorized():
    import json
    info = json.loads((ROOT / 'metadata' / 'PACKAGE_INFO.json').read_text(encoding='utf-8'))
    assert info['execution_authorized'] is False
    assert info['real_signed_release'] is False


def test_deferred_release_refresh_never_overwrites_selected_nested_route():
    source = ast.get_source_segment(
        read_window_sources(contract_anchor(__file__)),
        _method('_open_release_center'))
    assert "== 'publish-home'" in source
    assert "_navigation_requested_route" in source
    assert 'panel.show_home()' in source


def test_missing_version_returns_to_automatic_editor_without_losing_plan():
    source = ast.get_source_segment(
        read_window_sources(contract_anchor(__file__)),
        _method('_automatic_source_ready'))
    assert "self._set_usage_mode('automatic', persist=False)" in source
    assert 'Hedef sürüm gerekli' in source


def test_missing_version_preserves_source_plan_and_requires_explicit_retry():
    source = read_window_sources(contract_anchor(__file__))
    method = ast.get_source_segment(source, _method('_automatic_source_ready'))
    missing = method.split('if not version:', 1)[1].split('self.package_customization_prepare_automatic(', 1)[0]
    assert 'self._automatic_stages = None' not in missing
    retry = ast.get_source_segment(source, _method('_automatic_build'))
    assert 'source_phase_matches(pending, context)' in retry
    assert "pending['version'] = typed" in retry
    assert 'self._automatic_source_ready(context)' in retry
    assert 'self._start_automatic_stages(release=False)' in retry
