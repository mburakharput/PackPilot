"""Stable source-level contract reader for the modularized main-window UI.

Include the files that own the window's extracted UI and worker behavior.
"""
from pathlib import Path

_SRC_GROUPS = ("ui", "runner", "publishing", "github", "signing", "packaging")


def _resolve_source(root: Path, name: str) -> Path:
    direct = root / name
    if direct.exists():
        return direct
    for grp in _SRC_GROUPS:
        cand = root / "src" / grp / name
        if cand.exists():
            return cand
    return direct


def read_ui_contract(root):
    root = Path(root)
    return "\n".join(_resolve_source(root, name).read_text(encoding="utf-8") for name in
                     ("main.py", "theme_stylesheet.py", "navigation_controller.py",
                      "main_window_chrome.py", "main_navigation_workspace.py",
                      "main_page_builders.py", "expert_stage_controls.py",
                      "main_workflow_actions.py", "operation_journal_setup.py",
                      "worker_operation_start.py", "integrated_tool_pages.py",
                      "source_tool_controls.py",
                      "packpilot_core/ui/background_workers.py",
                      "packpilot_core/ui/automatic_mode_mixin.py",
                      "packpilot_core/ui/journal_progress_mixin.py",
                      "packpilot_core/ui/settings_github_mixin.py",
                      "packpilot_core/ui/expert_source_mixin.py",
                      "packpilot_core/ui/signing_actions_mixin.py"))


def read_release_center_contract(root):
    root = Path(root)
    return "\n".join(_resolve_source(root, name).read_text(encoding="utf-8") for name in
                     ("release_center_panel.py",
                      "packpilot_core/ui/release_center_tabs_mixin.py",
                      "packpilot_core/ui/release_center_source_mixin.py"))


WINDOW_MIXINS = (
    'packpilot_core/ui/automatic_mode_mixin.py',
    'packpilot_core/ui/expert_source_mixin.py',
    'packpilot_core/ui/journal_progress_mixin.py',
    'packpilot_core/ui/settings_github_mixin.py',
    'packpilot_core/ui/signing_actions_mixin.py',
    'packpilot_core/ui/background_workers.py',
)


def read_window_sources(test_file):
    """Read the desktop entry point and its extracted handlers for contract tests."""
    root = Path(test_file).resolve().parents[1]
    return '\n'.join(_resolve_source(root, item).read_text(encoding='utf-8-sig')
                     for item in ('main.py', *WINDOW_MIXINS))


def read_release_sources(test_file):
    return read_release_center_contract(Path(test_file).resolve().parents[1])


def read_builder_sources(test_file):
    root = Path(test_file).resolve().parents[1]
    return '\n'.join(_resolve_source(root, item).read_text(encoding='utf-8-sig')
                     for item in ('generic_exe.py', 'packpilot_core/adapters/planned_builder.py',
                                  'packpilot_core/adapters/python_builder.py'))


def read_contract_module(test_file, name):
    if Path(name).name == 'main.py':
        return read_window_sources(test_file)
    if Path(name).name == 'release_center_panel.py':
        return read_release_sources(test_file)
    return _resolve_source(Path(test_file).resolve().parents[1], name).read_text(encoding='utf-8-sig')
