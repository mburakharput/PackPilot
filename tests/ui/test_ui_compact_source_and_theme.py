from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ("\n".join((
    read_window_sources(contract_anchor(__file__)),
    (ROOT / 'src/ui/expert_stage_controls.py').read_text(encoding="utf-8"),
)))
WORKER = (ROOT / "src/runner/worker_event_handlers.py").read_text(encoding="utf-8")

def test_source_buttons_side_by_side_at_normal_compact_width():
    assert 'source_actions.addWidget(action, 0, index)' in SOURCE
    assert 'source_actions.setColumnStretch(0, 1)' in SOURCE
    assert 'source_actions.setColumnStretch(1, 1)' in SOURCE
    assert 'columns = max(1, min(max_columns, (available + GAP) // (ACTION_WIDTH + GAP)))' in SOURCE

def test_results_stay_in_compact_journal_and_keep_detailed_bottom_log():
    assert 'final_detail = message +' in WORKER
    assert "self.operation_log_lines.extend(('', final_detail))" in WORKER
    finished = WORKER.split('    def _finished(self, result):', 1)[1].split('    def ', 1)[0]
    assert 'self.stage_stack.setCurrentWidget(self.result_panel)' not in finished
    assert 'self.result_description.setPlainText(compact_result_display(summary))' in finished
    assert 'self.journal_report_view.setPlainText(self.result_description.toPlainText())' in finished
    assert 'self._journal_report_ready = True' in finished
    assert 'self._update_compact_journal()' in finished

def test_soft_theme_matched_dropdown_arrows_present():
    for theme in ("dark", "light"):
        assert (ROOT / "assets" / f"combo-chevron-{theme}.png").is_file()
    assert "QComboBox::down-arrow" in (ROOT / 'src/ui/theme_stylesheet.py').read_text(encoding='utf-8')
    assert "combo_arrow" in SOURCE
