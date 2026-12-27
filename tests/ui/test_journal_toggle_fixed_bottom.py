"""Expert Mode journal uses one fixed-position bottom-right toggle."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

MAIN = read_window_sources(contract_anchor(__file__)) + '\n' + (Path(__file__).resolve().parents[2] / 'src/ui/operation_journal_setup.py').read_text(encoding='utf-8')


def test_toggle_is_below_journal_not_in_top_header():
    assert 'journal_layout.addLayout(journal_header)' in MAIN
    assert '\n        layout.addLayout(journal_header)' not in MAIN
    assert MAIN.index('layout.addWidget(journal)') < MAIN.index('journal_toggle_row.addWidget(self.journal_reveal)')
    assert 'journal_toggle_row.addStretch(1)' in MAIN
    assert 'layout.addLayout(journal_toggle_row)' in MAIN


def test_same_button_toggles_and_renames():
    assert 'self.journal_reveal.clicked.connect(self._toggle_journal_panel)' in MAIN
    assert "self.journal_reveal.setText('Günlüğü gizle' if opened else 'Günlüğü göster')" in MAIN


def test_closed_expert_journal_hides_every_internal_utility():
    assert 'journal.setVisible(opened)' in MAIN
    assert "self._journal_open = self.config.get('journal_start_visible') is True" in MAIN
    assert 'self._journal_open = True' in MAIN
    assert 'journal_layout.addLayout(compact_footer)' in MAIN
    assert 'compact_footer.addLayout(log_footer, 0)' in MAIN
    assert 'self.log_copy.setVisible(bool(visible))' in MAIN
    assert 'self.log_filter.setVisible(bool(visible))' in MAIN
