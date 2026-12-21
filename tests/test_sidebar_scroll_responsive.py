"""Static UI regression for small Windows screens; no Qt runtime needed."""
from pathlib import Path
import ast

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "\n".join((ROOT / name).read_text(encoding="utf-8") for name in ('main.py', 'src/ui/main_navigation_workspace.py'))
ast.parse(SOURCE)


def test_sidebar_steps_scroll_without_hiding_workflow_switch():
    assert "self.nav_scroll = QScrollArea()" in SOURCE
    assert "self.nav_scroll.setWidget(nav_widget)" in SOURCE
    assert "sidebar_outer.addWidget(sidebar_header)" in SOURCE
    assert "sidebar_outer.addWidget(self.nav_scroll, 1)" in SOURCE
    assert "sidebar_header_layout.addWidget(self.mode_switch)" in SOURCE


def test_narrow_windows_have_no_horizontal_nav_scroll():
    assert "self.nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)" in SOURCE
    assert "self.setMinimumSize(680, 480)" in SOURCE


def test_switching_stages_resets_scrolled_content():
    assert "current_page.verticalScrollBar().setValue(0)" in SOURCE


def test_qshortcut_is_imported_from_qtgui():
    assert 'QShortcut' in SOURCE.split('from PySide6.QtGui import', 1)[1].split('\n', 1)[0]
