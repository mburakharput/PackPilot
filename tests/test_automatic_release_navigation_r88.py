"""Automatic-source build fallback must not select Release Center."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "main.py").read_text(encoding="utf-8")
# Both methods are inherited by MainWindow from their extracted page/action owners.
OWNERS = {
    '_prepare_full_draft': 'src/publishing/release_workflow_actions.py',
    '_open_generic_package': 'src/packaging/generic_package_page.py',
}
def method_node(name):
    path = ROOT / OWNERS[name]
    source = path.read_text(encoding='utf-8')
    tree = ast.parse(source, filename=str(path))
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    return source, node

def method_text(name):
    source, node = method_node(name)
    return ast.get_source_segment(source, node)

def test_automatic_source_fallback_keeps_automatic_navigation():
    text = method_text('_prepare_full_draft')
    assert '_start_automatic_stages(release=True, setup=True)' in text
    assert '_mark_primary_navigation' not in text


def test_automatic_navigation_takes_precedence_even_if_source_flag_is_present():
    text = method_text("_open_generic_package")
    assert "'automatic' if automatic else 'release-center' if release_source else 'package'" in text

def test_release_center_explicit_source_route_remains():
    release_source = (ROOT / "packpilot_core/ui/release_center_source_mixin.py").read_text(encoding="utf-8")
    assert 'self.host._start_automatic_stages(release=True,' in release_source


def test_source_only_transition_skips_modal_and_resets_automatic_return_context():
    text = method_text('_prepare_full_draft')
    assert 'QMessageBox' not in text
    assert '_launch' not in text


def test_explicit_release_source_route_is_not_removed():
    text = method_text("_open_generic_package")
    assert "'release-center' if release_source" in text


def test_source_only_route_uses_shared_pipeline_without_dialog():
    from types import SimpleNamespace
    from release_workflow_actions import ReleaseWorkflowActionsMixin

    operations = []
    host = SimpleNamespace(_start_automatic_stages=lambda **options: operations.append(options))
    ReleaseWorkflowActionsMixin._prepare_full_draft(host)
    assert operations == [{'release': True, 'setup': True}]

