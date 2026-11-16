"""Regression: source field widths and primary actions must not diverge through stylesheet."""
from ui_contract_sources import read_ui_contract

from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
MAIN = read_ui_contract(Path(__file__).resolve().parents[1])
STAGE = (ROOT/'expert_stage_layout.py').read_text(encoding='utf-8')
IDENTITY = (ROOT/'visual_identity.py').read_text(encoding='utf-8')

def test_source_app_and_repository_have_one_shared_width_and_height():
    assert 'source_control_width = 520' in MAIN
    for widget in ('expert_app_selection', 'expert_source_repository'):
        assert f'self.{widget}.setFixedWidth(source_control_width)' in MAIN
        assert f'self.{widget}.setFixedHeight(44)' in MAIN
    assert 'source_area.setFixedWidth(source_control_width)' in MAIN
    assert 'choice_group.setFixedWidth(source_mode_width)' in MAIN
    assert 'QComboBox#expertSourceApplicationChoice {{ min-width: 320px' not in MAIN

def test_source_buttons_same_absolute_dimensions_without_qss_padding():
    assert 'host.go.setFixedSize(320, 44)' in STAGE
    assert 'toggle.setFixedSize(320, 44)' in STAGE
    rule=MAIN.split('QPushButton#expertSourceAdvancedInline {{',1)[1].split('}}',1)[0]
    assert 'padding: 0px' in rule
    assert 'min-width: 320px' not in rule
    assert "toggle.removeEventFilter(toggle._caption_filter)" in STAGE

def test_next_button_is_one_line_legacy_shape_no_auto_icon():
    assert "button.setText('Sonraki aşama   →')" in STAGE
    assert 'button.setFixedSize(192, 44)' in STAGE
    assert "button.objectName() == 'expertSourceNext'" in IDENTITY
    assert 'padding: 0px' in MAIN.split('QPushButton#expertSourceNext {{',1)[1].split('}}',1)[0]


def test_source_identity_separator_visible_and_well_spaced():
    assert 'identity_separator.setFixedWidth(2)' in STAGE
    assert 'identity_separator.setFixedHeight(44)' in STAGE
    # Current compact identity layout uses 12 px; 17 px was the retired r20 sketch.
    assert 'identity_row.setSpacing(12)' in STAGE
    assert 'identity_row.addWidget(identity_separator)' in STAGE
    assert 'identity_row.addLayout(identity_text, 3)' in STAGE
    assert 'QFrame#expertSourceIdentityDivider {{ background: #637A9A; border: none; }}' in MAIN
