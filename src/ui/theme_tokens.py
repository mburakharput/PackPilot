"""PackPilot r88 appearance tokens; independent of Qt and platform state.

Keep the token order and exact colors stable: existing QSS rules and widget
palettes use the same values for both light and dark themes.
"""

from typing import NamedTuple


class ThemeColors(NamedTuple):
    background: str
    surface: str
    foreground: str
    muted: str
    accent: str
    border: str
    sidebar: str
    hover: str
    button_hover: str
    button_pressed: str


_DARK = ThemeColors(
    '#0d1421', '#161f2f', '#eff4fb', '#94a5bc', '#245FA8',
    '#2c394e', '#111b2c', '#253650', '#252c37', '#313945',
)
_LIGHT = ThemeColors(
    '#f3f5f9', '#ffffff', '#19293b', '#64748b', '#245FA8',
    '#dfe5ed', '#ffffff', '#ebf2fa', '#f1f2f4', '#e3e6ea',
)


def colors_for_theme(dark: bool) -> ThemeColors:
    """Return immutable design tokens without touching Qt or user settings."""
    return _DARK if dark else _LIGHT
