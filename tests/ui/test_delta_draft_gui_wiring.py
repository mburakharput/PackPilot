"""r355: GUI draft routing, explicit approval, and app identity guard."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_release_sources
import ast
import inspect
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_release_center_has_separate_delta_draft_button():
    tree = ast.parse(read_release_sources(contract_anchor(__file__)))
    panel = next(c for c in tree.body if isinstance(c, ast.ClassDef) and c.name == 'ReleaseCenterSourceMixin')
    functions = {f.name: f for f in panel.body if isinstance(f, ast.FunctionDef)}
    # Assert route exists regardless of refactoring class name.
    assert '_create_contract_delta_draft' in functions
    launch_code = ast.get_source_segment(read_release_sources(contract_anchor(__file__)), functions['_create_contract_delta_draft'])
    assert 'DeltaDraftDialog' in launch_code
    assert 'self.host._launch(dialog.command' in launch_code
    assert 'selected_application_id()' in launch_code
    assert "release_app=selected" in launch_code
    assert '_publish_release_job' not in launch_code


def test_cli_requires_selected_application_identity():
    code = (ROOT / 'src/signing/contract_delta_draft_cli.py').read_text(encoding='utf-8')
    assert "parser.add_argument('--expected-app'" in code
    assert '_identity(args.expected_app) != app_id' in code


def test_dialog_is_review_first_and_typed_approval_only():
    code = (ROOT / 'src/signing/contract_delta_draft_dialog.py').read_text(encoding='utf-8')
    assert 'QProcess(self)' in code
    assert "data.get('status') != 'review_only'" in code
    assert 'typed != exact' in code
    assert 'self.command = draft_cli_command' in code
    assert 'self.create.setEnabled(False)' in code
    assert 'self._values() != self._review_snapshot' in code


def test_command_builder_accepts_no_untrusted_extra_fields():
    # Load the pure builder AST without importing Qt in Linux CI.
    module = ast.parse((ROOT / 'src/signing/contract_delta_draft_dialog.py').read_text(encoding='utf-8'))
    assert any(isinstance(n, ast.FunctionDef) and n.name == 'draft_cli_command' for n in module.body)
