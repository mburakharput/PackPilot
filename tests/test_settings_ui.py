from pathlib import Path

SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')

def test_no_redundant_publication_badge():
    assert 'YEREL TEST  ·  YAYIN KAPALI' not in SOURCE
    assert "self.github_logo.setPixmap" in SOURCE

def test_settings_persist_non_sensitive_preferences():
    assert "def _open_settings(self):" in SOURCE
    assert "self.config['theme']" in SOURCE
    assert "self.config['default_execution_mode']" in SOURCE
    assert "self.config['journal_start_visible']" in SOURCE
    assert 'self._save_config()' in SOURCE

def test_projects_button_not_full_width():
    assert 'sidebar_footer.addWidget(self.recovery_button, 1)' in SOURCE
    assert 'layout.addWidget(self.recovery_button)' not in SOURCE
