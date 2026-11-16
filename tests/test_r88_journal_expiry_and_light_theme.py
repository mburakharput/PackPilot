"""R88 journal lifecycle and theme contract, usable without PySide6."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def source(name):
    return (ROOT / name).read_text(encoding='utf-8')

def test_completed_operation_schedules_30_second_journal_expiry():
    code = source('main.py')
    assert 'self._journal_auto_hide_ms = 30_000' in code
    assert 'self._schedule_journal_auto_hide()' in code
    assert 'QTimer.singleShot(self._journal_auto_hide_ms, self,' in code

def test_new_operation_invalidates_old_expiry_and_never_clears_active_work():
    code = source('main.py')
    assert 'self._journal_cleanup_generation += 1  # Invalidate a previous run' in code
    assert 'if generation != self._journal_cleanup_generation:' in code
    assert 'if self.thread is not None' in code

def test_report_and_raw_evidence_survive_transient_ui_cleanup():
    code = source('main.py')
    method = code.split('    def _expire_completed_journal(', 1)[1].split('    def _render_filtered_log(', 1)[0]
    assert "if getattr(self, '_journal_report_open', False):" in method
    assert 'self._current_journal_stages = ()' in method
    assert 'self.log.clear()' in method
    assert 'operation_log_lines.clear()' not in method
    assert 'journal_report_view.clear()' not in method

def test_custom_painted_stage_rows_follow_light_theme():
    painter = source('stage_status_label.py')
    main = source('main.py')
    assert "self.property('journalLightTheme') is True" in painter
    assert "'Bekliyor': '#334155'" in painter
    assert "'Çalışıyor': '#fff0c7'" in painter
    assert "row.setProperty('journalLightTheme', not dark)" in main
