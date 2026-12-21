"""Responsive Qt layout contract tests, runnable without a Windows display."""
from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path

SOURCE = "\n".join(
    (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/main_navigation_workspace.py', 'src/ui/operation_journal_setup.py')
)


def test_stage_action_grid_reflows_to_one_column():
    assert 'def _reflow_action_buttons(self):' in SOURCE
    assert 'columns = max(1, min(max_columns, (available + GAP) // (ACTION_WIDTH + GAP)))' in SOURCE
    assert 'from action_layout import ACTION_WIDTH, GAP' in SOURCE
    assert 'grid.addWidget(button, index // columns, index % columns)' in SOURCE
    assert 'def resizeEvent(self, event):' in SOURCE


def test_log_can_expand_without_losing_navigation():
    assert 'def _toggle_log_height(self):' in SOURCE
    assert "QKeySequence('Ctrl+L')" in SOURCE
    method = SOURCE.split('    def _toggle_log_height(self):', 1)[1].split('    def ', 1)[0]
    assert 'toggle_detail_log(self)' in method
    journal = (Path(__file__).resolve().parents[1] / 'src/ui/journal_actions.py').read_text(encoding='utf-8')
    assert 'window._set_detail_log_visible(not window.log_detail_visible)' in journal
    assert 'QDialog(self)' not in method
    assert 'journal_layout.addWidget(self.log)' in SOURCE
    assert 'self.log_copy.clicked.connect(self._copy_log)' in SOURCE


def test_sidebar_is_not_fixed_width():
    assert 'sidebar.setFixedWidth(310)' not in SOURCE
    assert 'sidebar.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)' in SOURCE
