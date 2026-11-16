"""R88: a single active catalog for three selectors, with opt-out respected."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _method_text(filename, method):
    text = (ROOT / filename).read_text(encoding='utf-8')
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == method:
            return ast.get_source_segment(text, node)
    raise AssertionError(method)


def test_fresh_install_has_builtin_options_but_explicit_empty_list_does_not():
    code = _method_text('main.py', 'saved_profile_ids')
    assert "if 'saved_project_profiles' not in self.config:" in code
    assert 'return set(BUILTIN_APPLICATIONS.values())' in code
    assert 'if isinstance(configured, list) else set()' in code


def test_release_chooser_only_draws_from_the_active_host_catalog():
    code = _method_text('release_center_panel.py', '_sync_home_application')
    assert "dict(getattr(self.host, 'project_meta', {}))" in code
    assert 'BUILTIN_CATEGORIES' not in code
    assert "'github:' + repository" not in code
    assert 'combo.addItem(app_icon, name, identity)' in code


def test_automatic_and_expert_share_canonical_model():
    code = (ROOT / 'main.py').read_text(encoding='utf-8')
    assert 'self.automatic_app_selection.setModel(self.app_choice.model())' in code
    assert 'self.expert_app_selection.setModel(self.app_choice.model())' in code


def test_saved_profile_ids_behavior_without_qt():
    import ast
    from catalog import APPLICATIONS
    tree = ast.parse((ROOT / 'main.py').read_text(encoding='utf-8'))
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'saved_profile_ids')
    wrapper = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
    namespace = {'SELF_APP': 'packpilot'}
    exec(compile(wrapper, 'main.py', 'exec'), namespace)
    method = namespace['saved_profile_ids']
    class Owner:
        def __init__(self, config):
            self.config = config
    assert method(Owner({})) == set(APPLICATIONS.values())
    assert method(Owner({'saved_project_profiles': []})) == set()
    assert method(Owner({'saved_project_profiles': ['rundows', 'package-pilotage']})) == {'rundows', 'packpilot'}
