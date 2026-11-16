"""Reference geometry: compact Source Management is distinct from full Windows visual acceptance."""
from ui_contract_sources import read_ui_contract

from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
MAIN = read_ui_contract(Path(__file__).resolve().parents[1])
STAGE = (ROOT / "expert_stage_layout.py").read_text(encoding="utf-8")

def test_reference_source_fields_are_44px_and_rows_12px():
    source = MAIN.split("expert_source_layout = QGridLayout(expert_source)", 1)[1].split("self.expert_source_panel = expert_source", 1)[0]
    for value in ("self.expert_app_selection.setFixedHeight(44)", "self.expert_source_repository.setFixedHeight(44)", "self.expert_source_path.setFixedSize(source_control_width, 44)", "self.expert_github_source_button.setFixedSize((source_mode_width - 8) // 2, 44)", "self.expert_local_source_button.setFixedSize((source_mode_width - 8) // 2, 44)", "expert_source_layout.setVerticalSpacing(12)"):
        assert value in source, value

def test_compact_action_buttons_and_progress_divider():
    assert "dot.setFixedSize(42, 42)" in STAGE
    assert "progress_divider.setObjectName('expertSourceProgressDivider')" in STAGE
    assert "toggle.setFixedSize(320, 44)" in STAGE
    assert "QPushButton#expertSourcePrimaryAction {{ min-height: 44px; max-height: 44px;" in MAIN

def test_selected_blue_and_inactive_neutral():
    assert "QPushButton#workflowModeButton:checked:enabled {{ background: {accent};" in MAIN
    assert "QPushButton#workflowModeButton:!checked {{ background: {surface};" in MAIN
    assert "QPushButton#expertStageProgressDot[currentStageDot=\"true\"] {{ background: {accent};" in MAIN
