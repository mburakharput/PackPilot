"""Regression for the actual combo-height bug reported on Windows in r26.

The stylesheet used to set min-height:0px *after* a fixed-height call,
which may re-polish the Qt combo to a shorter size than its siblings.
"""
from ui_contract_sources import read_ui_contract

from pathlib import Path

MAIN = read_ui_contract(Path(__file__).resolve().parents[1])


def test_source_app_and_source_area_both_520_by_44():
    assert 'source_control_width = 520' in MAIN
    assert 'self.expert_app_selection.setFixedHeight(44)' in MAIN
    assert 'self.expert_app_selection.setFixedWidth(source_control_width)' in MAIN
    assert 'app_choice_frame.setFixedSize(source_control_width, 44)' in MAIN
    assert 'source_area.setFixedWidth(source_control_width)' in MAIN
    assert 'source_area.setFixedHeight(44)' in MAIN


def test_combo_has_zero_margin_frame_and_fixed_size_policy():
    assert 'self.expert_app_selection.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)' in MAIN
    assert 'app_choice_frame_layout.setContentsMargins(0, 0, 0, 0)' in MAIN
    assert 'app_choice_frame_layout.setSpacing(0)' in MAIN
    assert 'expert_source_layout.addWidget(app_choice_frame, 1, 1)' in MAIN


def test_qss_does_not_override_fixed_height_with_zero_minimum():
    assert 'QComboBox#expertSourceApplicationChoice, QLineEdit#expertSourceRepository, QLineEdit#expertSourceDropField {{ padding-top: 0px; padding-bottom: 0px; min-height: 0px;' not in MAIN
    assert 'QComboBox#expertSourceApplicationChoice, QLineEdit#expertSourceRepository, QLineEdit#expertSourceDropField {{ padding-top: 0px; padding-bottom: 0px; }}' in MAIN
