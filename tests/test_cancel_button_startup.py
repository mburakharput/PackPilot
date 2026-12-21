"""Regression: Qt widgets must be created before first reference."""
import ast
from pathlib import Path


def test_cancel_button_is_initialized_before_use():
    source = (Path(__file__).resolve().parents[1] / "src/ui/main_window_chrome.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    initialization = []
    references = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "cancel_button":
            if isinstance(node.ctx, ast.Store):
                initialization.append(node.lineno)
            elif isinstance(node.ctx, ast.Load):
                references.append(node.lineno)
    assert initialization, "cancel_button must be assigned"
    assert references, "cancel_button must be used"
    assert min(initialization) < min(references), "cancel_button referenced before construction"


def test_no_early_cancel_button_access_in_constructor():
    source = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    main_window = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "MainWindow")
    init = next(node for node in main_window.body if isinstance(node, ast.FunctionDef) and node.name == "__init__")
    assigned = False
    for stmt in init.body:
        for node in ast.walk(stmt):
            if isinstance(node, ast.Attribute) and node.attr == "cancel_button":
                if isinstance(node.ctx, ast.Load):
                    assert assigned, "MainWindow.__init__ accesses cancel_button before it exists"
                elif isinstance(node.ctx, ast.Store):
                    assigned = True
