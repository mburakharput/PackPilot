"""Obsolete journal height choice is replaced by a startup visibility preference."""
from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path

MAIN = "\n".join(
    (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/main_page_builders.py', 'src/ui/operation_journal_setup.py', 'src/runner/worker_operation_start.py')
)


def test_journal_visibility_setting_replaces_dead_height_choice():
    assert "self.settings_journal_visibility.addItem('Gizli (varsayılan)', False)" in MAIN
    assert "self.settings_journal_visibility.addItem('Açık', True)" in MAIN
    assert "preferences.addRow('Günlüğün başlangıç görünümü', self.settings_journal_visibility)" in MAIN
    assert "self.settings_log_height" not in MAIN


def test_old_height_preference_is_retired_without_opening_log():
    assert "self._journal_open = self.config.get('journal_start_visible') is True" in MAIN
    assert "self.config.pop('log_height', None)" in MAIN
    assert "self.config['journal_start_visible'] = bool(self.settings_journal_visibility.currentData())" in MAIN
    assert "self._update_compact_journal()" in MAIN


def test_operations_still_reveal_journal_while_manual_toggle_keeps_history():
    assert '# A new real operation automatically reveals the journal on any page.' in MAIN
    assert "self._journal_open = not getattr(self, '_journal_open', False)" in MAIN
    toggle = MAIN.split('    def _toggle_journal_panel(self):',1)[1].split('    def _set_detail_log_visible',1)[0]
    assert 'self.log.clear()' not in toggle
