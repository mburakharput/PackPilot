from pathlib import Path

SOURCE = "\n".join(
    (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', 'src/ui/precheck_panel_actions.py', 'src/ui/source_tool_controls.py')
)

def test_precheck_cards_are_compact():
    assert 'card_layout.setSpacing(5)' in SOURCE
    assert 'row.setContentsMargins(9, 6, 9, 6)' in SOURCE
    assert 'icon.setFixedSize(27, 27)' in SOURCE

def test_source_actions_have_sensible_max_width():
    assert 'button.setMaximumWidth(230)' in SOURCE
    assert 'self.suggest_version_button.setMaximumWidth(275)' in SOURCE
    action_layout = (Path(__file__).resolve().parents[1] / 'src/ui/action_layout.py').read_text(encoding='utf-8')
    assert 'button.setFixedSize(width, ACTION_HEIGHT)' in action_layout
    assert 'ACTION_WIDTH = 320' in action_layout
    assert 'ACTION_HEIGHT = 44' in action_layout
    assert 'columns = max(1, min(max_columns, (available + GAP) // (ACTION_WIDTH + GAP)))' in SOURCE
