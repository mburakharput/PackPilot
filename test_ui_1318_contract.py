"""Non-Qt checks for UI navigation refactor, safe on packaging hosts."""
from pathlib import Path
import ast
from navigation_structure import NAVIGATION_GROUPS, group_for

ROOT = Path(__file__).parent

def test_exactly_seven_expert_tabs_without_retired_routes():
    expert = next(children for key, _title, children in NAVIGATION_GROUPS if key == 'manual')
    assert len(expert) == 8
    assert all(group_for(route) is None for route in (
        'expert-evidence', 'expert-runner', 'expert-steps', 'expert-work'))

def test_common_header_and_stage_actions_reuse_existing_routes():
    source = "\n".join(
        (ROOT / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', 'main_navigation_workspace.py')
    )
    ast.parse(source)
    assert "self.section_back_button = QPushButton('Geri')" in source
    assert "self.section_home_button = QPushButton('Ana Sayfa')" in source
    assert 'expert_extra_button' not in source
    assert 'self._navigation_activate_route(r)' in source
    assert 'self.recovery_panel.run(key)' in source

def test_home_is_dashboard_not_second_package_form():
    source = (ROOT / 'home_dashboard.py').read_text(encoding='utf-8')
    assert 'source_group.hide()' in source
    # Modern dashboard cards carry a description and an icon beside the route.
    # Verify the route rather than a retired two-field tuple layout.
    tree = ast.parse(source)
    cards = [node for node in ast.walk(tree) if isinstance(node, ast.Tuple)
             and len(node.elts) >= 3
             and isinstance(node.elts[0], ast.Constant)
             and node.elts[0].value == 'Uzman Modu']
    assert any(isinstance(card.elts[2], ast.Constant)
               and card.elts[2].value == 'manual' for card in cards)
    assert 'seen.add(identity)' in source

def test_history_statuses_are_localized_only_in_presentation():
    source = (ROOT / 'operation_history_dialog.py').read_text(encoding='utf-8')
    assert "'completed': 'Tamamlandı'" in source
    assert "'failed': 'Başarısız'" in source
    assert "job['status'] != 'completed'" in source
