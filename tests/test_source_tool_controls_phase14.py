"""Guard the stage-14 UI extraction without requiring a Qt runtime."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def _function():
    tree = ast.parse((ROOT / 'src/ui/source_tool_controls.py').read_text(encoding='utf-8'))
    return next(x for x in tree.body if isinstance(x, ast.FunctionDef) and x.name == 'initialize_source_and_tool_controls')

def test_source_control_builder_is_qt_ui_only_and_does_not_import_main():
    source = (ROOT / 'src/ui/source_tool_controls.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    imports = [n.module for n in tree.body if isinstance(n, ast.ImportFrom)]
    assert 'main' not in imports
    assert not any(isinstance(n, ast.Call) for n in tree.body)
    assert 'from tool_install import PACKAGES' in source

def test_builder_preserves_existing_source_and_signing_callbacks():
    text = ast.unparse(_function())
    for callback in ('_github_login', '_save_publisher_profile', '_save_owner_publisher_profile',
                     '_check_expert_source', '_automatic_build', '_register_key', '_generate_key',
                     '_sign_package', '_sign_reviewed_candidate'):
        assert f'self.{callback}' in text
    assert text.index('self.source = QLineEdit()') < text.index('self.output_path = QLineEdit()')
    assert text.index('self.output_path = QLineEdit()') < text.index('self.sign_button = QPushButton(')

def test_main_initializes_controls_before_workspace_and_stages():
    tree = ast.parse((ROOT / 'main.py').read_text(encoding='utf-8'))
    init = next(n for c in tree.body if isinstance(c, ast.ClassDef) and c.name == 'MainWindow'
                for n in c.body if isinstance(n, ast.FunctionDef) and n.name == '__init__')
    expressions = [ast.unparse(n) for n in init.body]
    index = next(i for i, e in enumerate(expressions) if 'initialize_source_and_tool_controls(self)' in e)
    workspace = expressions.index('initialize_navigation_workspace(self, layout, heading_row)')
    assert index < workspace
    assert 'initialize_source_and_tool_controls' in (ROOT / 'main.py').read_text(encoding='utf-8')

def test_builder_returns_each_layout_and_action_group_expected_by_init():
    result = _function().body[-1]
    assert isinstance(result, ast.Return)
    assert [e.id for e in result.value.elts] == [
        'source_form', 'build_form', 'primary_buttons', 'runner_buttons',
        'github_buttons', 'setup_row', 'signing_row', 'register', 'generate'
    ]
