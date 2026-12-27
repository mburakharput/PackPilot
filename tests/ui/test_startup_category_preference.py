from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ("\n".join((
    read_window_sources(contract_anchor(__file__)),
    (ROOT / 'src/ui/main_page_builders.py').read_text(encoding="utf-8"),
    (ROOT / 'src/ui/main_window_chrome.py').read_text(encoding="utf-8"),
)))


def test_default_startup_category_selector_available():
    assert "self.settings_start_category.addItem('Uygulamalar', 'applications')" in SOURCE
    assert "self.settings_start_category.addItem('Eklentiler', 'extensions')" in SOURCE
    assert "preferences.addRow('Otomatik Mod başlangıç kategorisi', self.settings_start_category)" in SOURCE


def test_startup_category_is_restored_before_initial_app_population():
    assert "self.category_choice.setCurrentIndex(startup_index)" in SOURCE
    main = read_window_sources(contract_anchor(__file__))
    assert main.index("initialize_window_selectors_and_result(self, layout, heading_subrow)") < main.index("self._changed_category(self.category_choice.currentText())")


def test_startup_category_is_saved_and_settings_ui_refreshed():
    assert "self.config['default_start_category'] = self.settings_start_category.currentData()" in SOURCE
    assert "self.settings_start_category.setCurrentIndex(1 if self.config.get('default_start_category') == 'extensions' else 0)" in SOURCE


def test_automatic_startup_category_now_affects_actual_selection():
    assert "self.usage_mode == 'automatic'" in SOURCE
    assert "self.config.get('default_start_category') == 'extensions'" in SOURCE
    assert "else 'Windows Uygulamaları'" in SOURCE
