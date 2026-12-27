"""GitHub status refresh stays asynchronous with the consolidated top bar."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

SRC = ("\n".join((
    read_window_sources(contract_anchor(__file__)),
    Path(__file__).resolve().parents[2].joinpath('src/ui/main_window_chrome.py').read_text(encoding='utf-8'),
)))


def test_github_header_check_button_has_real_callback():
    assert "self.github_status_button = QPushButton('Yenile')" in SRC
    assert 'self.github_status_button.clicked.connect(self._refresh_topbar)' in SRC
    assert 'self._github_check()' in SRC.split('    def _refresh_topbar(self):', 1)[1].split('    def _toggle_theme(', 1)[0]


def test_github_header_refresh_preserves_worker_and_connection_status():
    part = SRC.split('    def _github_check(self):', 1)[1].split('    def _launch(', 1)[0]
    assert 'self._set_github_connection_ui(status)' in part
    assert "self.github_status_button.setText('Yenile')" in SRC
    assert 'self.github_check_thread.started.connect(self.github_check_worker.run)' in part
    assert 'status = connection_status()' not in part


def test_github_status_disabled_during_jobs():
    part = SRC.split('    def _set_operation_controls(self, enabled):', 1)[1].split('    @Slot()', 1)[0]
    assert "'github_status_button'" in part
