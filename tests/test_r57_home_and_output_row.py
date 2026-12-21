"""Regression contracts for the home navigation and the 520px output row."""
from ui_contract_sources import read_ui_contract

from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
MAIN = read_ui_contract(Path(__file__).resolve().parents[1])
STAGE = (ROOT / "src/ui/expert_stage_layout.py").read_text(encoding="utf-8")

def test_home_has_no_redundant_navigation_or_overview_tab():
    assert "self.section_back_button.setVisible(not is_home)" in MAIN
    assert "self.section_home_button.setVisible(not is_home)" in MAIN
    assert "if entries and group not in ('home', 'release-center', 'test-center') and group != 'manual':" in MAIN
    assert "self.section_refresh_button.setVisible(is_home)" in MAIN
    assert "self.section_settings_button.hide()" in MAIN

def test_home_shortcuts_have_real_handlers():
    assert "self.section_refresh_button.clicked.connect(lambda checked=False: self.dashboard_page.refresh())" in MAIN
    assert "self.section_settings_button.clicked.connect(self._open_settings)" in MAIN

def test_output_folder_row_fits_reference_field_width():
    assert "folder.setFixedSize(424, 44)" in STAGE
    assert "browse.setFixedSize(88, 44)" in STAGE
    assert "output_row.setSpacing(8)" in STAGE
    assert "output_widget.setFixedSize(520, 44)" in STAGE
    assert 424 + 88 + 8 == 520
