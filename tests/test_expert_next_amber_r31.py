from ui_contract_sources import read_ui_contract
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN = read_ui_contract(Path(__file__).resolve().parents[1])
STAGE = (ROOT / "src/ui/expert_stage_layout.py").read_text(encoding="utf-8")


def test_every_stage_uses_amber_next_button_and_44_px_geometry():
    assert "button.setObjectName('expertSourceNext')" in STAGE
    assert 'button.setFixedSize(192, 44)' in STAGE
    assert "button.setText('Sonraki aşama   →')" in STAGE
    css = MAIN.split('QPushButton#expertSourceNext {{', 1)[1].split('}}', 1)[0]
    assert 'background: #E6AD36' in css
    assert 'color: #17202D' in css
    assert 'padding: 0px' in css


def test_next_button_has_hover_pressed_and_disabled_styles():
    assert 'QPushButton#expertSourceNext:hover' in MAIN
    assert 'QPushButton#expertSourceNext:pressed' in MAIN
    disabled = MAIN.split('QPushButton#expertSourceNext:disabled {{', 1)[1].split('}}',1)[0]
    assert 'background: {surface}' in disabled
    assert 'color: {muted}' in disabled


def test_other_active_selection_blue_is_unchanged():
    assert 'QPushButton#expertStageProgressDot[currentStageDot="true"] {{ background: {accent}' in MAIN
