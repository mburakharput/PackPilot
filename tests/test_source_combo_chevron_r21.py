"""Regression for the approved compact application selector styling.

Earlier r21 expectations (transparent, 40 px dropdown and 21x15 arrow)
were superseded by the shared r88 selector style. Keep the arrow visible,
the dropdown borderless, and the control sizing consistent across forms.
"""
from pathlib import Path
from ui_contract_sources import read_ui_contract

MAIN = read_ui_contract(Path(__file__).resolve().parents[1])


def _rule(selector):
    return MAIN.split(selector + ' {{', 1)[1].split('}}', 1)[0]


def test_source_combo_dropdown_matches_current_compact_style():
    rule = _rule('QComboBox#expertSourceApplicationChoice::drop-down')
    assert 'subcontrol-position: top right' in rule
    assert 'width: 28px' in rule
    assert 'border: 0' in rule
    assert 'background: {hover}' in rule
    assert 'border-top-right-radius: 7px' in rule
    assert 'border-bottom-right-radius: 7px' in rule
    assert 'width: 40px' not in rule


def test_source_combo_chevron_uses_shared_dimensions():
    rule = _rule('QComboBox#expertSourceApplicationChoice::down-arrow')
    assert 'image: url("{combo_arrow}")' in rule
    assert 'width: 13px' in rule
    assert 'height: 9px' in rule
    assert 'width: 21px' not in rule
    assert 'height: 15px' not in rule
    standard = _rule('QComboBox::down-arrow')
    assert 'width: 13px; height: 9px' in standard
