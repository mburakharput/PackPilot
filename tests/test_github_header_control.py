from pathlib import Path

SRC = Path(__file__).resolve().parents[1].joinpath('main.py').read_text(encoding='utf-8')


def test_github_header_check_button_has_real_callback():
    assert "self.github_status_button = QPushButton('Kontrol et')" in SRC
    assert 'self.github_status_button.clicked.connect(self._github_check)' in SRC


def test_github_header_becomes_refresh_after_check():
    part = SRC.split('    def _github_check(self):', 1)[1].split('    def _launch(', 1)[0]
    assert "self._set_github_connection_ui(status)" in part
    assert "self.github_status_button.setText('Yenile' if checked else 'Kontrol et')" in SRC
    assert 'status = connection_status()' in part


def test_github_status_disabled_during_jobs():
    part = SRC.split('    def _set_operation_controls(self, enabled):', 1)[1].split('    @Slot()', 1)[0]
    assert "'github_status_button'" in part
