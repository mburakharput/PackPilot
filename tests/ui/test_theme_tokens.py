"""Theme extraction contracts and frozen r88 color values."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path
from theme_tokens import colors_for_theme, ThemeColors


EXPECTED_DARK = (
    '#0d1421', '#161f2f', '#eff4fb', '#94a5bc', '#245FA8',
    '#2c394e', '#111b2c', '#253650', '#252c37', '#313945',
)
EXPECTED_LIGHT = (
    '#f3f5f9', '#ffffff', '#19293b', '#475569', '#245FA8',
    '#dfe5ed', '#ffffff', '#ebf2fa', '#f1f2f4', '#e3e6ea',
)


def test_theme_tokens_preserve_exact_r88_colors():
    assert tuple(colors_for_theme(True)) == EXPECTED_DARK
    assert tuple(colors_for_theme(False)) == EXPECTED_LIGHT


def test_theme_tokens_are_immutable_and_stable():
    dark = colors_for_theme(True)
    assert isinstance(dark, ThemeColors)
    assert colors_for_theme(True) is dark
    assert not hasattr(dark, '__dict__')


def test_theme_change_keeps_widget_update_and_qss_in_main_window():
    source = read_window_sources(contract_anchor(__file__))
    assert 'from theme_tokens import colors_for_theme' in source
    assert 'bg, surface, foreground, muted, accent, border, sidebar, hover, button_hover, button_press = colors_for_theme(dark)' in source
    assert 'self.setStyleSheet(build_main_stylesheet(' in source
    assert 'QMainWindow, QWidget' in (Path(__file__).resolve().parents[2] / 'src/ui/theme_stylesheet.py').read_text(encoding='utf-8')
    assert 'mark.set_theme(dark)' in source
    assert 'self._refresh_button_presentation()' in source


def test_theme_tokens_are_qt_independent():
    source = (Path(__file__).resolve().parents[2] / 'src/ui/theme_tokens.py').read_text(encoding='utf-8')
    assert 'PySide6' not in source
    assert 'QApplication' not in source
