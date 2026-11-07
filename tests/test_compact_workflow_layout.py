from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')

def test_precheck_cards_are_compact():
    assert 'card_layout.setSpacing(5)' in SOURCE
    assert 'row.setContentsMargins(9, 6, 9, 6)' in SOURCE
    assert 'icon.setFixedSize(27, 27)' in SOURCE

def test_source_actions_have_sensible_max_width():
    assert 'button.setMaximumWidth(230)' in SOURCE
    assert 'self.suggest_version_button.setMaximumWidth(275)' in SOURCE
    assert 'primary.setMaximumWidth(560)' in SOURCE
    assert 'secondary_toggle.setMaximumWidth(300)' in SOURCE
