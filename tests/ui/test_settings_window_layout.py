from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

SOURCE = ("\n".join((
    read_window_sources(contract_anchor(__file__)),
    Path(__file__).resolve().parents[2].joinpath('src/ui/main_page_builders.py').read_text(encoding='utf-8'),
)))


def test_window_size_preference_is_persisted():
    assert "self.config['window_layout'] = self.settings_window_layout.currentData()" in SOURCE
    assert "if self.settings_window_layout.currentData() == 'compact'" in SOURCE
    assert "if self.config.get('window_layout', 'wide') == 'wide'" in SOURCE


def test_appearance_scrolls_without_hiding_save_button():
    assert "appearance_scroll.setWidget(appearance_page)" in SOURCE
    assert "tabs.addTab(appearance_scroll, 'Görünüm')" in SOURCE
    assert 'outer.addLayout(footer)' in SOURCE


def test_all_four_appearance_settings_have_adaptive_inputs():
    assert 'preferences.setRowWrapPolicy(QFormLayout.WrapAllRows)' in SOURCE
    assert "preferences.addRow('Pencere düzeni', self.settings_window_layout)" in SOURCE
    assert 'combo.setMinimumHeight(44)' in SOURCE
