"""Ensure GUI expectations match the single embedded journal design.

Source-level checks run on platforms without Qt; runtime Qt checks remain
in ui/test_automatic_mode_ui.py and must be run on Windows before release.
"""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GUI = read_window_sources(contract_anchor(__file__))
TEST = (ROOT / 'tests' / 'ui/test_automatic_mode_ui.py').read_text(encoding='utf-8')


def test_journal_heading_remains_visible_when_details_are_closed():
    block = GUI.split('    def _set_detail_log_visible(self, visible):', 1)[1].split('    def ', 1)[0]
    assert 'self.log_title.setVisible(True)' in block
    assert "self.log.setVisible(bool(visible) or (self.usage_mode == 'manual' and not bool(getattr(self, '_current_journal_stages', ()))))" in block
    assert 'assert window.log_title.isVisible()' in TEST
    assert 'window.journal_reveal.click()' in TEST
    assert 'self.log_title.setVisible(opened)' in GUI


def test_obsolete_progress_panel_stays_hidden_during_and_after_operation():
    finish = GUI.split('    def _finish_automatic_progress(self, result):', 1)[1].split('    def ', 1)[0]
    assert 'self.automatic_progress_panel.setVisible(False)' in finish
    assert 'assert window.automatic_progress_panel.isVisible()' not in TEST
    assert 'assert not window.automatic_progress_panel.isVisible()' in TEST


def test_failed_and_skipped_states_are_not_silenced_by_ui_changes():
    test = TEST.split('def test_failed_progress_marks_active_failed_and_later_steps_skipped', 1)[1].split('\ndef ', 1)[0]
    assert "window._automatic_progress_states['source'] == 'Başarısız'" in test
    assert "window._automatic_progress_states['tests'] == 'Başlamadı · önceki aşama başarısız'" in test
    # Skipped-on-success is a distinct state; do not conflate it with a blocked failure.
    skipped = TEST.split('def test_progress_only_marks_observed_steps_and_skips_unrun_tests', 1)[1].split('\ndef ', 1)[0]
    assert "window._automatic_progress_states['tests'] == 'Atlandı'" in skipped
    assert "window.automatic_action_grid.isVisible()" in test


def test_detailed_log_copy_and_inline_expansion_remain_covered():
    assert "window.log_copy.click()" in TEST
    assert "QApplication.clipboard().text() == '\\n'.join(window.operation_log_lines)" in TEST
    assert 'window.log_toggle.click()' in TEST
    assert "self.log_toggle.setText('Ayrıntıları gizle' if visible else 'Ayrıntılı günlük')" in GUI
