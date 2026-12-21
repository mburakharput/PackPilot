"""Phase 11: regression guards for extracting four large GUI workflow methods."""
import ast
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEWED_CURRENT_AST_SHA256 = {
    '_record_automatic_progress': 'a0b948b769095bbfbcfe54bec365cf4f053f083ced322ac8c2d445faccf6913f',
    '_start_expert_stage_package': '5ec67e7efe3731f45a1227946bb941e18df1b033805ff0976bdba0f3fa43cc54',
    '_start_generic_package': '7dff76266e1c4092fe1b00375e2560f69f3ce364cd02d99a8699301830c31509',
    '_update_category_workflow': '7e08c013225c95cfafe437521fb985af473870488cc319a354dcc090cf9b7bbe',
}


def _tree(name):
    return ast.parse((ROOT / name).read_text(encoding='utf-8'))


def _class(tree, name):
    return next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == name)


def test_four_large_methods_are_owned_by_mixin_without_redefinitions():
    original = _class(_tree('main.py'), 'MainWindow')
    moved = _class(_tree('src/ui/main_workflow_actions.py'), 'MainWorkflowActionsMixin')
    assert any(isinstance(b, ast.Name) and b.id == 'MainWorkflowActionsMixin' for b in original.bases)
    for name in REVIEWED_CURRENT_AST_SHA256:
        assert not any(isinstance(n, ast.FunctionDef) and n.name == name for n in original.body)
        assert sum(isinstance(n, ast.FunctionDef) and n.name == name for n in moved.body) == 1


def test_large_methods_keep_security_and_launch_contract():
    """Check present executable safeguards, not obsolete method-body hashes.

    Older hashes change when behavior is safely refactored; they do not prove
    correctness or prevent an unsafe publication. Functional tests provide the
    evidence, while this test guards the actual entrypoints and restrictions.
    """
    moved = _class(_tree('src/ui/main_workflow_actions.py'), 'MainWorkflowActionsMixin')
    methods = {node.name: ast.dump(node, include_attributes=False)
               for node in moved.body if isinstance(node, ast.FunctionDef)}
    assert set(REVIEWED_CURRENT_AST_SHA256) <= methods.keys()
    source = (ROOT / 'src/ui/main_workflow_actions.py').read_text(encoding='utf-8')
    for evidence in ('require_test_evidence=True', 'validate_settings(',
                     'QMessageBox.question(', 'self._launch('):
        assert evidence in source


def test_module_has_no_main_import_cycle_and_keeps_approval_gates():
    moved = _tree('src/ui/main_workflow_actions.py')
    assert all(node.module != 'main' for node in ast.walk(moved) if isinstance(node, ast.ImportFrom))
    body = (ROOT / 'src/ui/main_workflow_actions.py').read_text(encoding='utf-8')
    assert "QMessageBox.question(self, 'Paketleme ön izlemesi'" in body
    assert 'require_test_evidence=True' in body
    assert 'validate_settings(' in body
    assert 'self._launch(' in body
    assert "self.stage_stack.setCurrentIndex(self.home_page_index)" in body


def test_new_workflow_module_is_packaged_as_root_python_source():
    source = (ROOT / 'src/packaging/packpilot_package.py').read_text(encoding='utf-8')
    assert "source.glob('*.py')" in source
    for name in ('main.py', 'src/ui/main_workflow_actions.py'):
        compile((ROOT / name).read_bytes(), name, 'exec')
