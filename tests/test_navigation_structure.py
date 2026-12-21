"""Sidebar routing must keep every core destination without duplicate main menus."""
from pathlib import Path
import ast

from navigation_structure import NAVIGATION_GROUPS, LEGACY_GROUPS, group_for


def test_exactly_seven_unique_top_level_groups():
    keys = [item[0] for item in NAVIGATION_GROUPS]
    assert keys == ['home', 'automatic', 'manual', 'test-center', 'release-center', 'history', 'settings']
    assert len(keys) == len(set(keys))


def test_every_nested_route_is_unique_and_known():
    routes = [route for _, _, children in NAVIGATION_GROUPS for route, _ in children]
    assert len(routes) == len(set(routes))
    assert all(group_for(route) is not None for route in routes)
    assert all(group_for(key) == group for key, group in LEGACY_GROUPS.items())


def test_expert_has_eight_stages_without_legacy_routes():
    expert = dict((key, children) for key, _, children in NAVIGATION_GROUPS)['manual']
    assert [r for r, _ in expert] == [
        'expert-source', 'expert-config', 'expert-customize', 'expert-test', 'expert-build',
        'expert-package', 'expert-sign', 'expert-release',
    ]
    assert all(group_for(route) is None for route in (
        'expert-evidence', 'expert-runner', 'expert-steps', 'expert-work',
    ))


def test_managed_actions_are_present_once_in_real_stages():
    from expert_action_catalog import EXPERT_ACTIONS
    assert len(EXPERT_ACTIONS) == 7
    actions = [action for items in EXPERT_ACTIONS.values()
               for _label, action in items if isinstance(action, str)]
    assert len(actions) == len(set(actions))
    assert set(actions) == {'source', 'audit', 'test', 'build', 'import-package',
                            'sign', 'readiness', 'plan', 'stage', 'metadata',
                            'migration-review', 'draft', 'verify-draft', 'publish'}


def test_legacy_extra_actions_menu_removed():
    from ui_contract_sources import read_ui_contract
    source = read_ui_contract(Path(__file__).resolve().parents[1])
    assert 'expert_extra_button' not in source
    assert 'Diğer Araçlar' not in source
    assert 'def _install_expert_actions(self):' in source
    assert 'self.recovery_panel.run(key)' in source


def test_ui_routes_reuse_existing_page_methods():
    source = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')
    tree = ast.parse(source)
    functions = {node.name for cls in tree.body if isinstance(cls, ast.ClassDef)
                 and cls.name == 'MainWindow' for node in cls.body
                 if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    required = ['_open_nested_navigation', '_open_expert_section', '_open_release_center',
                '_open_recovery', '_open_windows_test_center', '_open_operation_queue',
                '_open_generic_package', '_open_history_page', '_select_stage']
    # Methods moved to explicitly declared mixins remain part of MainWindow's MRO.
    main_class = next(cls for cls in tree.body if isinstance(cls, ast.ClassDef) and cls.name == 'MainWindow')
    for base in main_class.bases:
        if not isinstance(base, ast.Name) or not base.id.endswith('Mixin'):
            continue
        search_paths = (
            list(Path(__file__).resolve().parents[1].glob('*.py'))
            + list((Path(__file__).resolve().parents[1] / 'src').rglob('*.py'))
            + list((Path(__file__).resolve().parents[1] / 'packpilot_core' / 'ui').glob('*.py'))
        )
        matches = [path for path in search_paths
                   if path.name != 'main.py' and ('class ' + base.id) in path.read_text(encoding='utf-8')]
        assert len(matches) == 1, (base.id, matches)
        mixin_tree = ast.parse(matches[0].read_text(encoding='utf-8'))
        functions.update(node.name for cls in mixin_tree.body
                         if isinstance(cls, ast.ClassDef) and cls.name == base.id
                         for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)))
    assert set(required).difference({'_open_nested_navigation'}).issubset(functions)
    mixin = (Path(__file__).resolve().parents[1] / 'src/packaging/navigation_controller.py').read_text(encoding='utf-8')
    assert 'def _open_nested_navigation(self, route):' in mixin
    assert 'self.release_center_panel.tabs.setCurrentIndex' in mixin
    assert 'self.recovery_panel.tabs.setCurrentIndex' in mixin
    from ui_contract_sources import read_ui_contract
    assert "self._mark_primary_navigation('manual', route=route)" in read_ui_contract(Path(__file__).resolve().parents[1])
