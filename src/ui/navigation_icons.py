"""Original SVG navigation marks with consistent optical weight and DPI rendering."""
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPixmap, QPainter
from PySide6.QtSvg import QSvgRenderer
from functools import lru_cache

SHAPES = {
    'refresh-modern': '<path d="M20 7a8 8 0 0 0-13-2L3 9m0-6v6h6M4 17a8 8 0 0 0 13 2l4-4m0 6v-6h-6"/>',
    'home': '<path d="m3 10 9-7 9 7M5 9v12h5v-7h4v7h5V9"/>',
    'package': '<path d="m3 7 9-4 9 4v10l-9 4-9-4Zm0 0 9 4 9-4M12 11v10M7 5l10 4"/>',
    'projects': '<path d="M3 8V5h6l2 3h10v12H3ZM6 3h5l2 3h7"/>',
    'automatic': '<path d="m13 2-8 12h6l-1 8 9-13h-7Z"/><path d="m3 3 1 2m16 13 1 2"/>',
    'manual': '<path d="M14 3a7 7 0 0 0-8 9L2.5 17.5a2.8 2.8 0 0 0 4 4L12 16a7 7 0 0 0 9-8l-5 5-5-5 5-5Z"/>',
    'windows': '<path d="M3 4h8v7H3ZM14 4h7v7h-7ZM3 14h8v7H3ZM14 14h7v7h-7Z"/>',
    'queue': '<path d="M8 5h13M8 12h13M8 19h13"/><circle cx="3" cy="5" r="1"/><circle cx="3" cy="12" r="1"/><circle cx="3" cy="19" r="1"/>',
    # An outgoing parcel makes publishing distinct from downloading or source import.
    'release-center': '<path d="m3 10 8 4 8-4M3 10V6l8-4 8 4v4M3 10v8l8 4 8-4v-3M11 14v8M14 3h7v7m0-7-9 9"/>',
    'test-center': '<path d="M8 3h8M10 3v7l-6 9a2 2 0 0 0 2 3h12a2 2 0 0 0 2-3l-6-9V3M8 15h8"/>',
    'history': '<path d="M3 10a9 9 0 1 1 1 8M3 4v6h6M12 7v6l4 2"/>',
    'refresh': '<path d="M20 7v-5l-4 4a8 8 0 1 0 3.6 8M20 2v5h-5"/>',
    'activity': '<path d="M2 12h4l3-7 5 14 3-7h5"/>',
    # Refined three-control mark: crisp at 20-23 px, quieter than the old jagged cog.
    'settings': '<path d="M3 6h8m4 0h6M3 12h3m4 0h11M3 18h11m4 0h3"/><circle cx="13" cy="6" r="2"/><circle cx="8" cy="12" r="2"/><circle cx="16" cy="18" r="2"/>',
    'tools': '<path d="M14 4a6 6 0 0 0-7 7L3 18l3 3 7-7a6 6 0 0 0 7-7l-4 4-3-3 4-4Z"/>',
    'key': '<circle cx="8" cy="8" r="5"/><path d="m12 12 9 9m-5-5 3-3m0 6 3-3"/>',
    'config': '<path d="M5 3h14v18H5ZM8 8h8M8 12h5M8 16h8"/>',
    'extension': '<path d="M4 4h6a3 3 0 1 1 4 0h6v6a3 3 0 1 0 0 4v6h-6a3 3 0 1 0-4 0H4v-6a3 3 0 1 1 0-4Z"/>',
    'github': '<path d="M8 21v-4c-5 1-5-3-7-3m15 7v-4c0-1-.3-2-1-2 4-.5 6-2 6-6 0-2-1-3-2-4 0-1 0-2-.5-3-2 0-3 1-4 1-2-.5-4-.5-6 0-1 0-2-1-4-1-.5 1-.5 2-.5 3-1 1-2 2-2 4 0 4 2 5.5 6 6-.7 0-1 1-1 2"/>',
}


@lru_cache(maxsize=128)
def navigation_icon(key, *, dark=True, selected=False):
    # Selected main-menu icons share the Expert 'Sonraki aşama' amber accent.
    color = '#E6AD36' if selected else ('#cbd5e1' if dark else '#334155')
    body = SHAPES.get(key, SHAPES['package'])
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g fill="none" stroke="{color}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{body}</g></svg>'
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    icon = QIcon()
    for size in (20, 24, 32, 48, 64):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.transparent)
        painter = QPainter(pixmap)
        renderer.render(painter)
        painter.end()
        icon.addPixmap(pixmap)
    return icon


def apply_navigation_icons(window):
    from PySide6.QtCore import QSize
    dark = window.theme.currentIndex() == 0
    for key, button in getattr(window, 'primary_nav_buttons', {}).items():
        icon = navigation_icon(key, dark=dark, selected=button.isChecked())
        button.setIcon(icon)
        button.setIconSize(QSize(23, 23))
        action = getattr(window, 'compact_nav_actions', {}).get(key)
        if action:
            action.setIcon(icon)
    # Section tabs are rebuilt on navigation; always restore their icons on
    # both inactive and selected states (including theme changes).
    from PySide6.QtCore import QSize
    tab_icon_keys = {
        'expert-source': 'projects',
        'expert-config': 'config',
        'expert-customize': 'config',
        'expert-test': 'tools',
        'expert-build': 'windows',
        'expert-package': 'package',
        'expert-sign': 'key',
        'expert-release': 'release-center',
    }
    tab_body = getattr(window, 'section_tabs_body', None)
    if tab_body is not None:
        from PySide6.QtWidgets import QPushButton
        for tab in tab_body.findChildren(QPushButton):
            key = tab_icon_keys.get(tab.property('navigationRoute'))
            if key is not None:
                tab.setIcon(navigation_icon(key, dark=dark, selected=tab.isChecked()))
                tab.setIconSize(QSize(17, 17))
    from visual_identity import icon as brand_icon
    for index in range(window.category_choice.count()):
        name = window.category_choice.itemText(index)
        icon_name = 'extension-puzzle' if 'Eklenti' in name else 'windows-logo'
        window.category_choice.setItemIcon(index, brand_icon(icon_name, '#cbd5e1' if dark else '#334155'))
    window.category_choice.setIconSize(QSize(21, 21))
    for combo_name in ('home_category',):
        combo = getattr(window, combo_name, None)
        if combo is None:
            continue
        for index in range(combo.count()):
            name = combo.itemText(index)
            icon_name = 'extension-puzzle' if 'Eklenti' in name else 'windows-logo'
            combo.setItemIcon(index, brand_icon(icon_name, '#cbd5e1' if dark else '#334155'))
        combo.setIconSize(QSize(19, 19))
    for key, label in getattr(window, 'precheck_icons', {}).items():
        label.setPixmap(navigation_icon({'tools':'tools','github':'github','signing':'key','config':'config'}[key], dark=dark).pixmap(24,24))
        label.setStyleSheet('background: transparent; border: none;')
