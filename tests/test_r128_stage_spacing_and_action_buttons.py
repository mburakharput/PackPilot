"""Balanced stage progress and two primary package controls."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
STAGES=(ROOT/'src/ui/expert_stage_layout.py').read_text(encoding='utf-8')
CUSTOM=(ROOT/'src/ui/package_customization_panel.py').read_text(encoding='utf-8')

def test_eight_stages_have_fixed_equal_anchor_and_connector_slots():
    assert 'step.setFixedWidth(82)' in STAGES
    assert 'caption.setFixedWidth(82)' in STAGES
    assert 'dots.addWidget(step, 0)' in STAGES
    assert 'dots.addWidget(line_slot, 1)' in STAGES
    assert 'line_layout.setContentsMargins(0, 20, 0, 0)' in STAGES
    assert 'step._right_line = line' in STAGES

def test_package_buttons_share_responsive_horizontal_layout():
    assert "primary = QHBoxLayout(primary_widget) if route == 'expert-customize'" in STAGES
    assert 'primary.insertWidget(0, save_button, 1)' in CUSTOM
    assert 'primary.insertWidget(1, reset_button, 1)' in CUSTOM
    assert "QPushButton('Kaydet ve doğrula')" in CUSTOM
    assert "QPushButton('Varsayılanlara dön')" in CUSTOM
    assert 'setMaximumWidth(320)' in CUSTOM
