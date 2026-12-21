"""Regression: precheck stage content must not be accessed before stages exist."""
import ast
from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')


def test_precheck_installed_after_stage_sections_are_populated():
    tree = ast.parse(SOURCE)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'MainWindow')
    constructor = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == '__init__')
    def _calls(method):
        return [node.lineno for node in ast.walk(constructor)
                if isinstance(node, ast.Call) and ((isinstance(node.func, ast.Attribute) and node.func.attr == method) or (isinstance(node.func, ast.Name) and node.func.id == method))]
    finish = _calls('finish_stages')
    precheck = _calls('_install_precheck_panel')
    assert len(finish) == len(precheck) == 1
    assert finish[0] < precheck[0]


def test_precheck_target_is_created_by_stage_layout():
    stage_source = (Path(__file__).resolve().parents[1] / 'src/ui/expert_stage_layout.py').read_text('utf-8')
    assert "host._expert_stage_sections[index] = dict(" in stage_source
    assert "self._expert_stage_sections[4]['advanced']" in (Path(__file__).resolve().parents[1] / 'src/ui/precheck_panel_actions.py').read_text(encoding='utf-8')
