from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = read_window_sources(contract_anchor(__file__))
PAGE_SOURCE = (ROOT / 'src/ui/main_page_builders.py').read_text(encoding='utf-8')

def test_signing_directory_is_in_developer_profile_not_appearance():
    section = PAGE_SOURCE.split('def _build_settings_page(self, setup_row):', 1)[1]
    appearance = section.split("tabs.addTab(appearance_scroll, 'Görünüm')", 1)[0]
    publisher = section.split("tabs.addTab(appearance_scroll, 'Görünüm')", 1)[1].split("tabs.addTab(publisher_page, 'Geliştirici Profili')", 1)[0]
    assert 'signing_folder_title' not in appearance
    assert 'Ed25519 İmza Anahtarları' in publisher
    assert 'self.settings_key_directory' in publisher
    assert 'choose_keys_folder.clicked.connect(self._choose_signing_directory)' in publisher

def test_publisher_page_scrolls_independently_and_preserves_save():
    section = PAGE_SOURCE.split('def _build_settings_page(self, setup_row):', 1)[1]
    assert 'publisher_page = QScrollArea()' in section
    assert 'publisher_page.setWidget(publisher_body)' in section
    assert "save = QPushButton('Ayarları kaydet')" in section
    assert 'outer.addLayout(footer)' in section

def test_signing_directory_refreshes_without_mutating_or_generating_key():
    section = SOURCE.split('def _open_settings(self):', 1)[1].split('def _settings_form_values(self):', 1)[0]
    assert 'self.settings_key_directory.setText(str(configured_signing_directory(SIGNING_SETTINGS)))' in section
    choice = SOURCE.split('def _choose_signing_directory(self):', 1)[1].split('def _save_settings(self):', 1)[0]
    assert 'centralize_keys(SIGNING_SETTINGS, location)' in choice
    assert 'self.thread is not None' in choice
