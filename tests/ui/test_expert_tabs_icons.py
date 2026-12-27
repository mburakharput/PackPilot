"""Expert-stage navigation contracts for the eight-card chooser."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path
import ast
from navigation_structure import NAVIGATION_GROUPS

ROOT = Path(__file__).resolve().parents[2]
MAIN = read_window_sources(contract_anchor(__file__))
ICONS = (ROOT / 'src/ui/navigation_icons.py').read_text(encoding='utf-8')


def _method(name):
    locations = [('packpilot_core/ui/expert_source_mixin.py', 'ExpertSourceMixin'), ('src/packaging/navigation_controller.py', 'NavigationControllerMixin'),
                 ('main.py', 'MainWindow'), ('src/ui/main_page_builders.py', 'MainPageBuildersMixin')]
    for filename, owner in locations:
        source = (ROOT / filename).read_text(encoding='utf-8')
        tree = ast.parse(source)
        cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == owner)
        node = next((node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name), None)
        if node is not None:
            return ast.get_source_segment(source, node)
    raise AssertionError(f'Method not found: {name}')


def test_expert_sidebar_opens_eight_card_chooser():
    navigation = _method('_navigation_activate_primary')
    assert "if group == 'manual':" in navigation
    assert 'self._open_expert_overview()' in navigation
    assert "self.stage_stack.setCurrentWidget(self.expert_overview_page)" in _method('_open_expert_overview')


def test_all_eight_stages_have_distinct_routes_and_consistent_icons():
    stages = next(entries for group, _, entries in NAVIGATION_GROUPS if group == 'manual')
    assert len({route for route, _ in stages}) == len(stages) == 8
    assert all(not label[0].isdigit() for _, label in stages)
    overview = _method('_open_expert_overview')
    assert "card = ExpertChooserCard(route, name," in overview
    component = (ROOT / "src/ui/expert_chooser_card.py").read_text(encoding="utf-8")
    assert "self.setObjectName('expertStageCard')" in component
    assert "self.setProperty('navigationRoute', route)" in component
    assert "self.mark = ExpertStageMark(route, 36" in component
    assert "self.section_tabs_scroll.hide()" in overview
    for route, _ in stages:
        assert f"'{route}':" in ICONS


def test_source_stage_has_its_own_app_selector_and_preserves_shared_model():
    layout = _method('_reflow_workflow_steps')
    assert "self.expert_app_selection.setObjectName('expertSourceApplicationChoice')" in layout
    assert "self.expert_app_selection.setModel(self.app_choice.model())" in layout
    assert "self.expert_app_selection.currentIndexChanged.connect(self.app_choice.setCurrentIndex)" in layout
