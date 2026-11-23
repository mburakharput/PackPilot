"""Stable source-level contract reader for the modularized main-window UI.

Include the files that own the window's extracted UI and worker behavior.
"""
from pathlib import Path


def read_ui_contract(root):
    root = Path(root)
    return "\n".join((root / name).read_text(encoding="utf-8") for name in
                     ("main.py", "theme_stylesheet.py", "navigation_controller.py",
                      "main_window_chrome.py", "main_navigation_workspace.py",
                      "main_page_builders.py", "expert_stage_controls.py",
                      "main_workflow_actions.py", "operation_journal_setup.py",
                      "worker_operation_start.py", "integrated_tool_pages.py", "source_tool_controls.py"))
