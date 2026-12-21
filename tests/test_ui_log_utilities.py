"""Safe log tools and stage navigation contracts."""
from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path

SOURCE = "\n".join(
    (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
    for filename in ('main.py', *WINDOW_MIXINS, 'src/ui/operation_journal_setup.py')
)


def test_log_copy_has_explicit_empty_log_feedback():
    assert 'def _copy_log(self):' in SOURCE
    assert 'if not contents:' in SOURCE
    assert 'QApplication.clipboard().setText(contents)' in SOURCE
    assert 'self.log_copy.clicked.connect(self._copy_log)' in SOURCE


def test_clear_affects_only_visible_log():
    method = SOURCE.split('    def _clear_log(self):', 1)[1].split('    def _toggle_log_height', 1)[0]
    assert 'self.log.clear()' in method
    assert 'unlink(' not in method and 'rmtree(' not in method
    assert 'self.log_clear.clicked.connect(self._clear_log)' in SOURCE


def test_stage_shortcuts_are_retained_and_navigate_to_stage():
    assert 'for stage_number in range(1, 9):' in SOURCE
    assert "QKeySequence(f'Ctrl+{stage_number}')" in SOURCE
    assert 'self._stage_shortcuts.append(shortcut)' in SOURCE
    shortcuts = SOURCE.split('for stage_number in range(1, 9):', 1)[1].split(
        'self._stage_shortcuts.append(shortcut)', 1)[0]
    assert 'self._navigation_activate_route(' in shortcuts
    assert 'NAVIGATION_GROUPS[2][2][index][0]' in shortcuts


def test_copy_button_uses_clipboard_icon_and_copies_entire_log_even_when_collapsed():
    assert "QIcon(str(ROOT / 'assets' / 'icons' / 'copy.svg'))" in SOURCE
    copy_method = SOURCE.split('    def _copy_log(self):', 1)[1].split('    def ', 1)[0]
    assert "getattr(self, 'operation_log_lines', ())" in copy_method
    assert 'self.log_detail_visible' not in copy_method
    assert 'QApplication.clipboard().setText(contents)' in copy_method

