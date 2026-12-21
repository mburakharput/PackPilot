"""r326: repeated Release Center sidebar selections must not re-enter costly setup."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]


def test_sidebar_reselection_does_not_refresh_or_rebuild_active_page():
    source = (ROOT / 'main.py').read_text('utf-8')
    ast.parse(source)
    method = source.split('    def _open_release_center(', 1)[1].split('    def _open_dashboard(', 1)[0]
    guard = method.split('        if already_visible:', 1)[1].split('        self.result_panel.hide()', 1)[0]
    assert 'return' in guard
    assert 'panel.refresh()' not in guard
    assert 'QTimer.singleShot(0, self, show_and_refresh)' in method
    assert 'self.stage_stack.currentWidget() is not panel' in method


def test_initial_refresh_does_not_double_rebuild_source_preview():
    source = (ROOT / 'src/ui/release_center_panel.py').read_text('utf-8')
    ast.parse(source)
    method = source.split('    def refresh(self, *, force=True):', 1)[1].split('    def sync_application(', 1)[0]
    assert 'self.sync_application(self.host.selected_application_id())' in method
    assert 'self._sync_home_application()\n        self.refresh_source_intelligence()' not in method
