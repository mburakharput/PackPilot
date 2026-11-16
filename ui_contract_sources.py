"""Stable source-level contract reader for the modularized main-window UI.

CSS lives in theme_stylesheet.py and navigation methods in
navigation_controller.py. Include real source, never synthetic source snippets.
"""
from pathlib import Path


def read_ui_contract(root):
    root = Path(root)
    return "\n".join((root / name).read_text(encoding="utf-8") for name in
                     ("main.py", "theme_stylesheet.py", "navigation_controller.py"))
