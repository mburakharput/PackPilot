"""The agreed seven-stage chooser contract without requiring a Qt runtime."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path
import ast
ROOT = Path(__file__).resolve().parents[2]
MAIN = read_window_sources(contract_anchor(__file__))
LAYOUT = (ROOT/'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
LAYOUT += '\n' + (ROOT / 'packpilot_core/ui/stage_chrome.py').read_text(encoding='utf-8')
NAV = (ROOT/'src/packaging/navigation_controller.py').read_text(encoding='utf-8')

def test_seven_cards_replace_horizontal_tabs_in_stage_view():
    assert "card = ExpertChooserCard(route, name," in MAIN
    assert "self.setObjectName('expertStageCard')" in (ROOT/'src/ui/expert_chooser_card.py').read_text(encoding='utf-8')
    assert "self.stage_stack.setCurrentWidget(self.expert_overview_page)" in MAIN
    assert "self.section_tabs_scroll.hide()" in MAIN
    assert "self.section_heading.setText(next(" in NAV
    assert "card.clicked.connect(lambda checked=False, r=route: self._navigation_activate_route(r))" in MAIN

def test_single_shared_stage_layout_has_compact_guidance_and_fixed_navigation():
    assert "guide.setObjectName('expertStageGuidance')" in LAYOUT
    assert "details.hide()" in LAYOUT
    assert "advanced_widget.hide()" in LAYOUT
    assert "back.setObjectName('expertBackToStages')" in LAYOUT
    assert "host._open_expert_overview()" in LAYOUT
    assert "('Önceki aşama'," in LAYOUT
    assert "('Sonraki aşama'," in LAYOUT
    assert LAYOUT.index("content.addWidget(details_widget)") < LAYOUT.index("content.addWidget(primary_heading)")

def test_all_stage_routes_present_and_handlers_reused():
    tree=ast.parse(LAYOUT)
    literal=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='STAGES' for x in n.targets))
    stages=ast.literal_eval(literal.value)
    assert len(stages)==8
    assert len({stage[1] for stage in stages})==8
    assert "host._navigation_activate_route(r)" in LAYOUT
    assert "host.release_publish_button" in LAYOUT
    assert "host._start_expert_stage_package" in LAYOUT
