"""Responsive navigation behavior tests (Qt tests run on Windows)."""
from pathlib import Path
import ast

SOURCE = (Path(__file__).resolve().parents[1] / 'main.py').read_text(encoding='utf-8')


def test_primary_labels_are_not_replaced_with_abbreviations():
    for name in ('Projeden paket hazırla', 'Projelerim', 'Otomatik Mod', 'Manuel Mod',
                 'İşlem Geçmişi', 'İşlem Kuyruğu', 'Windows Test Merkezi', 'Ayarlar'):
        assert repr(name) in SOURCE


def test_compact_navigation_uses_same_handlers_as_full_navigation():
    assert 'self.compact_navigation_menu.addAction(label)' in SOURCE
    assert 'action.triggered.connect(lambda checked=False, callback=handler: callback())' in SOURCE
    assert 'self.primary_nav_buttons[key] = nav_button' in SOURCE
    assert 'self.compact_nav_actions[key] = action' in SOURCE


def test_no_tiny_font_or_hard_clipped_menu():
    assert "self.primary_navigation.setFixedWidth(216)" in SOURCE
    assert "self.width() < 1080" in SOURCE
    assert 'self.primary_navigation.setVisible(not compact)' in SOURCE
    assert 'self.compact_navigation_button.setVisible(compact)' in SOURCE
    assert 'self._update_primary_navigation_layout()' in SOURCE
    assert 'setFixedWidth(182)' not in SOURCE


def test_menu_tracks_active_page_in_both_forms():
    assert 'action.setChecked(item_key == key)' in SOURCE
    assert 'button.setChecked(item_key == key)' in SOURCE
