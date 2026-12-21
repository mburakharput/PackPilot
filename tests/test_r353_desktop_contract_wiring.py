"""Source-level wiring coverage in environments without Windows/PySide6.

Real Qt/Windows smoke tests remain required before release.
"""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _method(filename, method):
    tree = ast.parse((ROOT/filename).read_text(encoding='utf-8'))
    return next(n for c in tree.body if isinstance(c, ast.ClassDef)
                for n in c.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
                and n.name == method)


def _calls(node):
    return [n.func.attr if isinstance(n.func, ast.Attribute) else n.func.id
            for n in ast.walk(node) if isinstance(n, ast.Call)
            and isinstance(n.func, (ast.Name, ast.Attribute))]


def test_generic_expert_delta_uses_signed_entry_not_generic_setup():
    node = _method('src/ui/main_workflow_actions.py', '_start_generic_package')
    calls = _calls(node)
    assert '_launch_signed_delta_contract' in calls
    assert 'generic_setup_gate' in calls
    assert node.lineno > 0


def test_automatic_delta_uses_identical_signed_entry():
    node = _method('packpilot_core/ui/automatic_mode_mixin.py', '_start_automatic_stages')
    assert '_launch_signed_delta_contract' in _calls(node)


def test_dialog_requires_explicit_evidence_and_no_publish_action():
    source = (ROOT/'src/signing/contract_delivery_ui.py').read_text(encoding='utf-8')
    for marker in ('capability_path', 'signature_path', 'public_key',
                   'old_root', 'new_root', 'installed_updater', 'signing_private_key'):
        assert marker in source
    assert 'publish_release' not in source


def test_cli_never_includes_remote_publish():
    source = (ROOT/'src/signing/contract_delivery_command.py').read_text(encoding='utf-8')
    assert 'verified_publishing_handoff' in source
    assert 'enqueue_verified_delivery' in source
    assert 'run_verified_delivery' in source
    assert 'publish_release(' not in source


def test_frozen_launcher_has_non_publishing_child_dispatch():
    source = (ROOT/'src/packaging/frozen_bootstrap.py').read_text(encoding='utf-8')
    assert '--packpilot-contract-delta' in source
    assert 'contract_delivery_command' in source
    classifier = (ROOT/'src/runner/worker_operation_classification.py').read_text(encoding='utf-8')
    assert "'contract_delta'" in classifier
