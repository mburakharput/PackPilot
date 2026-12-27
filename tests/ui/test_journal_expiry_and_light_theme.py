"""R88 journal lifecycle and theme contract, usable without PySide6."""
from tests.helpers.paths import contract_anchor
from pathlib import Path
from ui_contract_sources import read_contract_module

ROOT = Path(__file__).resolve().parents[2]

def source(name):
    return read_contract_module(contract_anchor(__file__), name)

def test_release_journal_survives_other_operations_30_second_expiry():
    assert 'self._journal_auto_hide_ms = 30_000' in source('operation_journal_setup.py')
    assert 'QTimer.singleShot(self._journal_auto_hide_ms, self,' in source('main.py')
    finish = source('worker_event_handlers.py').split('    def _finished(', 1)[1]
    assert "('universal_release_review', 'github_source_pr')" in finish
    assert 'if not preserve_titles:\n            self._schedule_journal_auto_hide()' in finish

def test_new_operation_invalidates_old_expiry_and_never_clears_active_work():
    code = source('main.py')
    assert 'self._journal_cleanup_generation += 1  # Invalidate a previous run' in source('worker_operation_start.py')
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
