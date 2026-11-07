from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "main.py").read_text(encoding="utf-8")

def test_source_buttons_side_by_side_at_normal_compact_width():
    assert "available < 455 else 2" in SOURCE
    assert "source_actions_grid.setColumnStretch(0, 1)" in SOURCE
    assert "source_actions_grid.setColumnStretch(1, 1)" in SOURCE

def test_results_show_summary_panel_and_keep_detailed_bottom_log():
    assert 'final_detail = message +' in SOURCE
    assert "self.operation_log_lines.extend(('', final_detail))" in SOURCE
    finished = SOURCE.split('    def _finished(self, result):', 1)[1].split('    def ', 1)[0]
    assert 'self.stage_stack.setCurrentWidget(self.result_panel)' in finished
    assert 'self.result_description.setPlainText(summary)' in finished
    assert 'self.result_panel.setVisible(False)' not in finished

def test_soft_theme_matched_dropdown_arrows_present():
    for theme in ("dark", "light"):
        assert (ROOT / "assets" / f"combo-chevron-{theme}.png").is_file()
    assert "QComboBox::down-arrow" in SOURCE
    assert "combo_arrow" in SOURCE
