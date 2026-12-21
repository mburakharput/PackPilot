"""Regression checks for mode-specific actions in the main workspace."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "\n".join(
    (ROOT / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', 'src/ui/main_workflow_actions.py')
)
TREE = ast.parse(SOURCE)


def method_source(name):
    method = next(node for node in ast.walk(TREE)
                  if isinstance(node, ast.FunctionDef) and node.name == name)
    return ast.unparse(method)


def test_actions_commands_live_in_actions_stage_not_local_build_stage():
    catalog = (ROOT / 'src/packaging/expert_action_catalog.py').read_text(encoding='utf-8')
    assert "('GitHub Actions ile Çalış', ('callback', 'github-actions'))" in catalog
    assert "('Yerel Derlemeye Geç', ('callback', 'local-build-mode'))" in catalog
    stages = ((ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
              + '\n' + (ROOT / 'packpilot_core/ui/stage_chrome.py').read_text(encoding='utf-8'))
    assert "'expert-build', 'Derleme Merkezi'" in stages


def test_main_content_filters_remote_and_local_controls():
    method = method_source('_update_category_workflow')
    assert "self.execution_mode == 'actions'" in method
    assert "self.execution_mode == 'local'" in method
    for name in ('artifact_select_button', 'artifact_download_button',
                 'live_preflight_button', 'job_plan_button', 'monitor_button',
                 'local_package_review'):
        assert name in method
    assert "('Hazır İmzalı Paketi İçe Aktar', 'import-package')" in (ROOT / 'src/packaging/expert_action_catalog.py').read_text(encoding='utf-8')
    assert 'self.local_extension_verify.setVisible(extension)' in method


def test_local_review_uses_modern_package_stage_without_legacy_tabs():
    assert 'self._inspect_release_job()' in method_source('_open_local_package_review')
    stages = ((ROOT / 'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
              + '\n' + (ROOT / 'packpilot_core/ui/stage_chrome.py').read_text(encoding='utf-8'))
    assert "buttons = [review, open_folder_btn, go_sign_btn]" in stages
    assert "'expert-package'" in (ROOT / 'src/packaging/expert_action_catalog.py').read_text(encoding='utf-8')
