from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_github_connect_button_has_theme_sensitive_embedded_icon():
    source = read_window_sources(contract_anchor(__file__))
    assert 'self.github_login_button.setIcon(QIcon(str(github_mark)))' in source
    assert 'github-light.png' in source and 'github-dark.png' in source
    for name in ('github-light.png', 'github-dark.png'):
        icon = ROOT / 'assets' / name
        assert icon.is_file()
        assert icon.read_bytes().startswith(b'\x89PNG\r\n\x1a\n')


def test_actions_mode_uses_same_job_validation_and_expert_controls():
    source = read_window_sources(contract_anchor(__file__))
    panel = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    assert "self.recovery_panel.apply_execution_mode(mode)" in source
    assert 'self.recovery_panel.run(key)' in source
    assert 'def run(self, action):' in panel


def test_shared_project_management_survives_mode_change():
    panel = (ROOT / 'src/ui/recovery_panel.py').read_text(encoding='utf-8')
    assert "tabs.addTab(self.project_scroll, 'Projeler')" in panel
    assert "self.job = QLineEdit(self)" in panel
    assert "self.job.textChanged.connect(self.refresh_job_status)" in panel
    assert 'self.actions_tab' not in panel
