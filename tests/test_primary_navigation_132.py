"""Compact and full navigation must have equivalent routes, even on small windows."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'src/ui/main_navigation_workspace.py').read_text(encoding='utf-8')
MAIN_SOURCE = (ROOT / 'main.py').read_text(encoding='utf-8')
NAV_SOURCE = (Path(__file__).resolve().parents[1] / 'src/packaging/navigation_controller.py').read_text(encoding='utf-8')


def test_compact_navigation_shares_primary_handlers():
    assert "self.compact_navigation_menu.addAction(label)" in SOURCE
    assert 'action.triggered.connect(lambda checked=False, k=key: self._navigation_activate_primary(k))' in SOURCE
    assert 'nav_button.clicked.connect(lambda checked=False, k=key: self._navigation_activate_primary(k))' in SOURCE


def test_full_menu_becomes_popup_on_narrow_windows():
    assert 'self.primary_navigation.setFixedWidth(216)' in SOURCE
    assert 'self.width() < 1080' in MAIN_SOURCE
    assert 'self.primary_navigation.setVisible(not compact)' in MAIN_SOURCE
    assert 'self.compact_navigation_button.setVisible(compact)' in MAIN_SOURCE


def test_back_and_home_share_position_and_respect_settings():
    assert "self.section_back_button = QPushButton('Geri')" in SOURCE
    assert "self.section_home_button = QPushButton('Ana Sayfa')" in SOURCE
    assert 'header_row.addWidget(self.section_back_button)' in SOURCE
    assert 'header_row.addWidget(self.section_home_button)' in SOURCE
    assert 'self._navigation_can_leave(previous[0])' in NAV_SOURCE
    assert 'self._navigation_can_leave(\'home\')' in NAV_SOURCE


def test_active_menu_and_tab_are_distinct_visual_states():
    assert 'button.setChecked(item_key == group)' in NAV_SOURCE
    assert 'action.setChecked(item_key == group)' in NAV_SOURCE
    assert 'button.setChecked(child_route == active_route)' in NAV_SOURCE
