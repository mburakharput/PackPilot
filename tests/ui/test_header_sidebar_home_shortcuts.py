"""Release UI contract: unified shortcuts, system status and safe updater."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def test_topbar_replaces_duplicate_settings_with_status():
    main = (read_window_sources(contract_anchor(__file__)) + '\n'
            + (ROOT / 'src/ui/main_window_chrome.py').read_text(encoding='utf-8'))
    assert "self.system_status_button = QPushButton('Sistem Durumu')" in main
    assert 'heading_row.addWidget(self.system_status_button)' in main
    assert "self.settings_button.hide()" in main
    assert "self.system_status_button.setIcon(navigation_icon('activity', dark=dark))" in main
    assert 'self.github_status_button.clicked.connect(self._refresh_topbar)' in main
    assert 'self.theme_toggle.clicked.connect(self._toggle_theme)' in main

def test_sidebar_update_checks_existing_signed_update_panel():
    main = (read_window_sources(contract_anchor(__file__)) + '\n'
            + (ROOT / 'src/ui/main_page_builders.py').read_text(encoding='utf-8') + '\n'
            + (ROOT / 'src/ui/main_navigation_workspace.py').read_text(encoding='utf-8'))
    assert "self.sidebar_version_label = QLabel('Sürüm ' + self._installed_version())" in main
    assert "self.sidebar_update_button = QPushButton('')" in main
    assert 'self.sidebar_update_button.setFixedSize(30, 30)' in main
    assert "self.sidebar_update_button.setAccessibleName('Güncellemeleri denetle')" in main
    assert 'self.sidebar_update_button.clicked.connect(self._check_updates_from_sidebar)' in main
    assert "button.setText('✓')" in main
    assert 'panel.check()  # Signed check only' in main
    assert 'self.app_update_panel.status_changed.connect(self._sidebar_update_status_changed)' in main

def test_dashboard_navigation_icons_match_destinations():
    dashboard = (ROOT / 'src/ui/home_dashboard.py').read_text(encoding='utf-8')
    assert "('Otomatik Mod', 'Hızlı ve sihirbaz destekli paketleme.', 'automatic', '#247BD5', 'automatic')" in dashboard
    assert "('Uzman Modu', 'Yedi aşamayı ayrıntılı yönetin.', 'manual', '#755CE3', 'manual')" in dashboard
    assert "('Yayın Merkezi', 'release-center', host._open_release_center)" in dashboard
    assert "('İşlem Geçmişi', 'history', host._open_history_page)" in dashboard
    assert "self.dashboard_page.refresh_navigation_icons(dark)" in read_window_sources(contract_anchor(__file__))

def test_settings_mark_is_refined_and_theme_aware():
    icons = (ROOT / 'src/ui/navigation_icons.py').read_text(encoding='utf-8')
    assert "'settings': '<path d=" in icons
    assert 'circle cx=\"13\" cy=\"6\"' in icons
    assert "color = '#E6AD36' if selected" in icons
    assert "'activity': '<path d=" in icons
    assert "'refresh': '<path d=" in icons
