"""R88: a single active catalog for three selectors, with opt-out respected."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import WINDOW_MIXINS, read_window_sources
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _method_text(filename, method):
    from ui_contract_sources import read_contract_module
    text = read_contract_module(contract_anchor(__file__), filename)
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == method:
            return ast.get_source_segment(text, node)
    raise AssertionError(method)


def test_fresh_install_uses_registered_projects_not_builtins():
    code = _method_text('main.py', 'saved_profile_ids')
    assert "from project_registry import load" in code
    assert "return {p['id'] for p in load(" in code
    assert 'BUILTIN_APPLICATIONS' not in code


def test_release_chooser_only_draws_from_the_active_host_catalog():
    code = _method_text('packpilot_core/ui/release_center_source_mixin.py', '_sync_home_application')
    assert "dict(getattr(self.host, 'project_meta', {}))" in code
    assert 'BUILTIN_CATEGORIES' not in code
    assert "'github:' + repository" not in code
    assert 'combo.addItem(app_icon, name, identity)' in code


def test_automatic_and_expert_share_canonical_model():
    code = "\n".join(
        (ROOT / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/main_page_builders.py')
    )
    assert 'self.automatic_app_selection.setModel(self.app_choice.model())' in code
    assert 'self.expert_app_selection.setModel(self.app_choice.model())' in code


def test_saved_profile_ids_behavior_without_qt(tmp_path):
    from project_registry import save_project
    registry = tmp_path / 'local-state' / 'projects.json'
    save_project(registry, {'id': 'rundows', 'name': 'RunDows',
                            'repository': 'mburakharput/RunDows', 'kind': 'windows'})
    tree = ast.parse(read_window_sources(contract_anchor(__file__)))
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'saved_profile_ids')
    wrapper = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
    from types import SimpleNamespace
    namespace = {'_main_mod': lambda: SimpleNamespace(registry_path=lambda: registry)}
    exec(compile(wrapper, 'main.py', 'exec'), namespace)
    method = namespace['saved_profile_ids']
    assert method(object()) == {'rundows'}
