from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_github_connect_button_has_theme_sensitive_embedded_icon():
    source = (ROOT / 'main.py').read_text(encoding='utf-8')
    assert 'self.github_login_button.setIcon(QIcon(str(github_mark)))' in source
    assert 'github-light.png' in source and 'github-dark.png' in source
    for name in ('github-light.png', 'github-dark.png'):
        icon = ROOT / 'assets' / name
        assert icon.is_file()
        assert icon.read_bytes().startswith(b'\x89PNG\r\n\x1a\n')


def test_actions_mode_hides_embedded_local_job_operations():
    source = (ROOT / 'main.py').read_text(encoding='utf-8')
    panel = (ROOT / 'recovery_panel.py').read_text(encoding='utf-8')
    assert "self.recovery_panel.apply_execution_mode(mode)" in source
    assert "self.recovery_panel.apply_execution_mode('local' if extension else self.execution_mode)" in source
    assert 'self.tabs.setTabVisible(index, local)' in panel
    assert 'self.tabs.setCurrentIndex(0)' in panel


def test_shared_project_management_survives_mode_change():
    panel = (ROOT / 'recovery_panel.py').read_text(encoding='utf-8')
    assert "tabs.addTab(project_tab, 'Projeler')" in panel
    assert "tabs.addTab(job_tab, 'İş klasörü')" in panel
    assert 'self.actions_tab = actions_tab' in panel
