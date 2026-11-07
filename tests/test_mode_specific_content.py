"""Regression checks for mode-specific actions in the main workspace."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'main.py').read_text(encoding='utf-8')
TREE = ast.parse(SOURCE)


def method_source(name):
    method = next(node for node in ast.walk(TREE)
                  if isinstance(node, ast.FunctionDef) and node.name == name)
    return ast.unparse(method)


def test_actions_commands_live_in_actions_stage_not_local_build_stage():
    assert "runner_buttons + github_buttons[:3]" in SOURCE
    assert "'4  ·  Derleme ve test paketleme'" in SOURCE
    assert '[self.automate], extra=build_form' in SOURCE


def test_main_content_filters_remote_and_local_controls():
    method = method_source('_update_category_workflow')
    assert "self.execution_mode == 'actions'" in method
    assert "self.execution_mode == 'local'" in method
    for name in ('artifact_select_button', 'artifact_download_button',
                 'live_preflight_button', 'job_plan_button', 'monitor_button',
                 'local_package_review'):
        assert name in method
    assert "('Hazır imzalı paketi doğrula', 'import-package')" in (ROOT / 'recovery_panel.py').read_text(encoding='utf-8')
    assert 'self.local_extension_verify.setVisible(extension)' in method


def test_local_review_opens_embedded_job_actions_not_a_new_window():
    assert 'self.recovery_panel.tabs.setCurrentIndex(2)' in SOURCE
    assert 'self._open_recovery()' in method_source('_open_local_package_review')
    assert 'self.tabs = tabs' in (ROOT / 'recovery_panel.py').read_text(encoding='utf-8')
