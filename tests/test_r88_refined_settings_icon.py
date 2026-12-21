"""Ayarlar uses a crisp, theme-aware control mark in the shared navigation."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_settings_icon_uses_three_balanced_slider_knobs():
    source = (ROOT / 'src/ui/navigation_icons.py').read_text(encoding='utf-8')
    assert "'settings': '<path d=" in source
    assert 'circle cx="13" cy="6"' in source
    assert 'circle cx="8" cy="12"' in source
    assert 'circle cx="16" cy="18"' in source
    assert "color = '#E6AD36' if selected" in source
    assert "button.setIcon(icon)" in source
