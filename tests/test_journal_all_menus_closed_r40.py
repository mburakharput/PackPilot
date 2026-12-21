"""Global journal visibility must not depend on the current menu or size."""
from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path

SRC = "\n".join(
    (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/operation_journal_setup.py', 'src/runner/worker_operation_start.py')
)


def _body(name, next_name):
    return SRC.split('    def ' + name + '(', 1)[1].split('    def ' + next_name + '(', 1)[0]


def test_initial_journal_closed_and_button_keeps_same_anchor():
    assert "self._journal_open = self.config.get('journal_start_visible') is True" in SRC
    assert 'self.journal_reveal.clicked.connect(self._toggle_journal_panel)' in SRC
    assert 'journal_toggle_row.addWidget(self.journal_reveal)' in SRC
    assert 'self.journal_reveal.setText(\'Günlüğü gizle\' if opened else \'Günlüğü göster\')' in SRC


def test_global_visibility_unaffected_by_route_or_window_height():
    body = _body('_update_compact_journal', '_render_filtered_log')
    assert "opened = bool(getattr(self, '_journal_open', False))" in body
    assert 'journal.setVisible(opened)' in body
    assert 'self.log_title.setVisible(opened)' in body
    assert 'self.log_toggle.setVisible(opened)' in body
    assert 'expert_page' not in body
    assert 'self.height()' not in body


def test_real_operation_opens_and_manual_toggle_can_close_without_clearing():
    assert '# A new real operation automatically reveals the journal on any page.' in SRC
    toggle = _body('_toggle_journal_panel', '_set_detail_log_visible')
    assert "self._journal_open = not getattr(self, '_journal_open', False)" in toggle
    assert 'self.log.clear()' not in toggle


def test_closed_journal_hides_internal_utilities():
    body = _body('_update_compact_journal', '_render_filtered_log')
    for line in ('self.log_filter.setVisible(detail)', 'self.log_copy.setVisible(detail)',
                 "self.log_clear.setVisible(detail and self.usage_mode == 'manual')"):
        assert line in body
