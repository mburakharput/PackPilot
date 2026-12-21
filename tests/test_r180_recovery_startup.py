"""Regression for r179 startup crash: RecoveryPanel.items did not exist."""
import ast
from pathlib import Path


def test_recovery_items_initialized_before_first_selection_callback():
    source = Path(__file__).resolve().parents[1] / "src/ui/recovery_panel.py"
    module = ast.parse(source.read_text(encoding="utf-8"))
    panel = next(node for node in module.body if isinstance(node, ast.ClassDef) and node.name == "RecoveryPanel")
    init = next(node for node in panel.body if isinstance(node, ast.FunctionDef) and node.name == "__init__")
    assignments = [node for node in ast.walk(init) if isinstance(node, (ast.Assign, ast.AnnAssign))]
    positions = [node.lineno for node in assignments
                 if any(isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)
                        and target.value.id == "self" and target.attr == "items"
                        for target in (node.targets if isinstance(node, ast.Assign) else [node.target]))]
    callback = [node.lineno for node in ast.walk(init)
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name) and node.func.value.id == "self"
                and node.func.attr == "_project_selection_changed"]
    assert positions and callback
    assert min(positions) < min(callback), "items must be initialized before callback"


def test_first_empty_selection_is_safe():
    source = (Path(__file__).resolve().parents[1] / "src/ui/recovery_panel.py").read_text(encoding="utf-8")
    assert "self.items = []" in source
