"""r365: UI stage callbacks must not require a managed recovery job or GitHub draft listing."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_expert_primary_sign_is_bound_to_verified_local_build():
    source = read_window_sources(contract_anchor(__file__))
    tree = ast.parse(source)
    main = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == 'ExpertSourceMixin')
    block = next(node for node in main.body if isinstance(node, ast.FunctionDef) and node.name == '_run_expert_action')
    code = ast.get_source_segment(source, block)
    assert "if action == 'sign':" in code
    assert "return self._sign_package('current')" in code
    assert "return self.recovery_panel.run(action)" in code
    assert "_check_existing_draft_then_continue" not in code


def test_stage_sign_button_routes_through_expert_dispatcher():
    source = read_window_sources(contract_anchor(__file__))
    stage = source.split('    def _install_expert_actions(', 1)[1].split('    def _show_expert_actions(', 1)[0]
    assert "if action in ('test', 'build', 'sign'):" in stage
    assert 'self._run_expert_action(key)' in stage
    assert 'self.recovery_panel.run(key)' in stage  # retained for *other* managed operations


def test_automatic_tests_start_locally_without_draft_preflight():
    source = read_window_sources(contract_anchor(__file__))
    block = source.split('    def _automatic_source_ready(', 1)[1].split('    def _continue_automatic_build(', 1)[0]
    assert 'begin_tests()' in block
    assert '_check_existing_draft_then_continue(' not in block
    assert "self._run_expert_action('test')" in block


def test_verified_signer_enforces_current_context_and_digest():
    source = (ROOT / 'src/signing/expert_verified_signing.py').read_text('utf-8')
    assert "_expert_build_verified_context" in source
    assert "_expert_build_verified_commit" in source
    assert "verified_result_receipt(result)" in source
    assert "receipt['sha256'] != pending['sha256']" in source
