"""Original Package Pilotage identity and a coherent vector action icon set."""
from pathlib import Path
from functools import lru_cache

APP_NAME = 'PackPilot'
TAGLINE = 'Koddan pakete, kontrollü yayına.'
ROOT = Path(__file__).resolve().parents[2]
LOGO = ROOT / 'assets' / 'packpilot-logo.png'

# All paths are original, drawn on a 24-unit grid. No platform emoji glyphs.
SHAPES = {
    'home': '<path d="m3 10 9-7 9 7M5 9v12h5v-7h4v7h5V9"/>',
    'automatic': '<path d="m13 2-8 12h6l-1 8 9-13h-7Z"/>',
    'package': '<path d="m3 7 9-4 9 4v10l-9 4-9-4Z M3 7l9 4 9-4 M12 11v10 M8 5l9 4v4"/>',
    'source': '<path d="m8 6-6 6 6 6m8-12 6 6-6 6m-3-15-2 18"/>',
    'source-inspect': '<path d="M5 3h9l5 5v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Z M14 3v5h5 M7 10h5 M7 14h3"/><circle cx="15" cy="15" r="3"/><path d="m17.2 17.2 3.3 3.3"/>',
    'build': '<path d="m4 20 8-8m-4-7 3-3 4 4-3 3m-1 0 9 9-3 3-9-9 M4 4l4 1-3 3Z"/>',
    'test': '<path d="M9 3h6m-5 0v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3 M8 14h8m-6 3 2 2 3-4"/>',
    'upload': '<path d="M12 16V3m-5 5 5-5 5 5 M4 15v5h16v-5"/>',
    'download': '<path d="M12 3v13m-5-5 5 5 5-5 M4 17v4h16v-4"/>',
    'verify': '<path d="m12 2 8 4v6c0 5-8 10-8 10S4 17 4 12V6Z M8 12l3 3 5-6"/>',
    'sign': '<path d="m4 20 5-1 11-11-4-4L5 15Z M13 7l4 4 M3 22h18"/>',
    'key': '<circle cx="8" cy="9" r="5"/><path d="m12 13 8 8m-4-4 3-3m-6 0 3-3"/>',
    'history': '<path d="M4 8a9 9 0 1 1-1 7 M3 3v6h6 M12 7v6l4 2"/>',
    'queue': '<path d="M8 5h13M8 12h13M8 19h13"/><circle cx="3" cy="5" r="1"/><circle cx="3" cy="12" r="1"/><circle cx="3" cy="19" r="1"/>',
    'settings': '<path d="M4 6h16M4 12h16M4 18h16"/><circle cx="9" cy="6" r="2"/><circle cx="16" cy="12" r="2"/><circle cx="8" cy="18" r="2"/>',
    'folder': '<path d="M3 6h7l2 3h9v11H3Z M3 9h18"/>',
    'computer': '<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 22h8m-4-5v5"/>',
    # Platform and technology marks intentionally follow the existing 24-unit icon grid.
    'windows-logo': '<path d="M2 4.2 11 3v8.3H2Zm11-1.5L22 1v10.3h-9ZM2 12.8h9V21l-9-1.3Zm11 0h9V23l-9-1.3Z"/>',
    'extension-puzzle': '<path d="M3 4h6c-.4-2 1-3 3-3s3.4 1 3 3h6v6c2-.4 3 1 3 3s-1 3.4-3 3v5h-6c.4-2-1-3-3-3s-3.4 1-3 3H3v-6c2 .4 3-1 3-3s-1-3.4-3-3Z"/>',
    'fingerprint': '<path d="M4 12v-1a8 8 0 0 1 16 0v2 M7 11a5 5 0 0 1 10 0v3 M10 11a2 2 0 0 1 4 0v5 M4 16q1 4 4 6 M7 15q0 5 4 8 M17 17q-1 4-3 6 M20 16q0 4-2 6"/>',

    'github': '<circle cx="6" cy="4" r="2"/><circle cx="18" cy="6" r="2"/><circle cx="6" cy="20" r="2"/><path d="M6 6v12m0-4c8 0 12-2 12-6"/>',
    'refresh': '<path d="M20 9a8 8 0 0 0-14-4L3 8m0-6v6h6 M4 15a8 8 0 0 0 14 4l3-3m0 6v-6h-6"/>',
    'cancel': '<rect x="4" y="4" width="16" height="16" rx="4"/><path d="m9 9 6 6m0-6-6 6"/>',
    'copy': '<rect x="8" y="8" width="13" height="13" rx="2"/><path d="M16 4V2H2v14h2"/>',
    'back': '<path d="M21 12H3m7-7-7 7 7 7"/>',
    'more': '<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
    'sun': '<circle cx="12" cy="12" r="4"/><path d="M12 1v3m0 16v3M1 12h3m16 0h3M4 4l2 2m12 12 2 2M4 20l2-2M18 6l2-2"/>',
    'runner': '<path d="M3 3h18v7H3Zm0 11h18v7H3Z M6 6h1m-1 11h1m4-11h7m-7 11h7"/>',
    'book': '<path d="M12 6c-3-3-6-3-10-2v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-4-1-7-1-10 2Zm0 0v15"/>',
    'medical': '<path d="M9 3h6v6h6v6h-6v6H9v-6H3V9h6Z"/>',
    'video': '<rect x="2" y="4" width="20" height="16" rx="3"/><path d="m10 8 6 4-6 4Z M2 8h5M2 16h5m10-8h5m-5 8h5"/>',
    'music': '<path d="M10 17V4l10-2v13 M10 7l10-2"/><ellipse cx="6" cy="18" rx="4" ry="3"/><ellipse cx="16" cy="16" rx="4" ry="3"/>',
    'route': '<path d="M6 20V9a6 6 0 0 1 12 0v11 M3 20h6m6 0h6 M12 4v3m0 4v3m0 4v3"/>',
    'theatre': '<path d="m3 4 8 2v7c0 5-4 7-4 7s-4-3-4-7Z m10 2 8-2v9c0 4-4 7-4 7s-3-2-4-5 M5 9h3m7 0h3M5 13q2 3 4 0m6 1q2-3 4 0"/>',
    'map': '<path d="m2 5 6-3 8 3 6-3v17l-6 3-8-3-6 3Z M8 2v17m8-14v17"/>',
    'cap': '<path d="m2 8 10-5 10 5-10 5Z M6 10v7c4 3 8 3 12 0v-7 M22 8v9"/>',
    'save': '<path d="M3 3h15l3 3v15H3Z M7 3v6h10V3 M7 21v-8h10v8"/>',
    'delete': '<path d="M3 6h18M9 3h6m-10 3 1 15h12l1-15 M10 10v7m4-7v7"/>',
    'add': '<circle cx="12" cy="12" r="9"/><path d="M12 7v10m-5-5h10"/>',
    'search': '<circle cx="10" cy="10" r="7"/><path d="m15 15 7 7"/>',
    'link': '<path d="m9 8 4-4a5 5 0 0 1 7 7l-4 4 M15 16l-4 4a5 5 0 0 1-7-7l4-4m0 7 8-8"/>',
    'play': '<circle cx="12" cy="12" r="10"/><path d="m10 7 7 5-7 5Z"/>',
    'tag': '<path d="M3 3h9l10 10-9 9L3 12Z"/><circle cx="8" cy="8" r="1.5"/>',
    'plan': '<path d="M7 3h14v19H3V7 M3 3l2 2 4-4 M7 10h10m-10 5h10m-10 4h6"/>',
}


@lru_cache(maxsize=256)
def icon(name, color='#5AAAF2', *, badge=False):
    from PySide6.QtCore import QByteArray, QRectF, Qt
    from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
    from PySide6.QtSvg import QSvgRenderer
    body = SHAPES.get(name, SHAPES['package'])
    weight = '2.35' if badge else '1.8'
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g fill="none" stroke="{color}" stroke-width="{weight}" stroke-linecap="round" stroke-linejoin="round">{body}</g></svg>'
    pixmap = QPixmap(72, 72)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    if badge:
        painter.setPen(QPen(QColor('#d2dae4'), 2))
        painter.setBrush(QColor('#ffffff'))
        painter.drawRoundedRect(QRectF(1, 1, 70, 70), 15, 15)
    bounds = QRectF(12, 12, 48, 48) if badge else QRectF(0, 0, 72, 72)
    if name == 'github':
        # Bundled GitHub mark, not the generic repository-branch drawing.
        mark = QPixmap(str(ROOT / 'assets' /
            ('github-light.png' if QColor(color).lightness() >= 130 else 'github-dark.png')))
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        painter.drawPixmap(bounds, mark, QRectF(mark.rect()))
    else:
        if name in ('windows-logo', 'extension-puzzle'):
            svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g fill="{color}" stroke="none">{body}</g></svg>'
        QSvgRenderer(QByteArray(svg.encode())).render(painter, bounds)
    painter.end()
    return QIcon(pixmap)


def action_name(label):
    text = label.casefold()
    if 'ana sayfa' in text:
        return 'home'
    if text == 'otomatik mod':
        return 'automatic'
    if text == 'manuel mod':
        return 'settings'
    if 'bilgisayar' in text or text in {'yerel derleme', 'yerel dosyadan derle', 'yerel kaynak'}:
        return 'computer'
    if text in {'otomatik', 'manuel'}:
        return 'route' if text == 'otomatik' else 'settings'
    exact = {'ok': 'verify', 'cancel': 'cancel', 'yes': 'verify', 'no': 'cancel', 'apply': 'verify'}
    if text in exact:
        return exact[text]
    rules = [('temizle', 'delete'), ('kaldır', 'delete'), ('sil', 'delete'), ('kaydet', 'save'),
             ('düzenle', 'sign'), ('ekle', 'add'), ('yeni proje', 'add'), ('vazgeç', 'cancel'),
             ('ayar', 'settings'), ('gelişmiş', 'settings'), ('etkinlik', 'settings'),
             ('kopyala', 'copy'), ('iptal', 'cancel'), ('durdur', 'cancel'),
             ('günlük', 'history'), ('günlüğ', 'history'), ('geçmiş', 'history'), ('önceki', 'history'), ('kuyru', 'queue'),
             ('anahtar', 'key'), ('parmak', 'key'), ('imza', 'sign'), ('doğrula', 'verify'),
             ('kontrol', 'verify'), ('kanıt', 'verify'), ('taslak', 'upload'), ('yayın', 'upload'),
             ('yükle', 'upload'), ('indir', 'download'), ('github', 'github'), ('runner', 'runner'),
             ('actions', 'runner'), ('bilgisayar', 'computer'), ('klasör', 'folder'), ('konum', 'folder'),
             ('dosya', 'folder'), ('proje', 'folder'), ('test', 'test'), ('derle', 'build'),
             ('oluştur', 'package'), ('paket', 'package'), ('kayna', 'source'), ('yenile', 'refresh'),
             ('güncelle', 'refresh'), ('dön', 'back'), ('geri', 'back'), ('diğer', 'more'),
             ('seç', 'folder'), ('gözat', 'folder'), ('bağlan', 'link'), ('bul', 'search'),
             ('başlat', 'play'), ('plan', 'plan'), ('sürüm', 'tag'), ('incele', 'search')]
    return next((name for word, name in rules if word in text), 'package')


def apply(window):
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QPushButton, QToolButton
    window.setWindowIcon(QIcon(str(LOGO)))
    dark = window.theme.currentIndex() == 0
    base = '#cbd5e1' if dark else '#334155'
    palette = {'delete': '#f87171' if dark else '#b91c1c',
               'cancel': '#f87171' if dark else '#b91c1c',
               'verify': '#4ade80' if dark else '#15803d',
               'package': '#60a5fa' if dark else '#2563eb',
               'build': '#60a5fa' if dark else '#2563eb',
               'key': '#fbbf24' if dark else '#a16207',
               'sign': '#fbbf24' if dark else '#a16207', 'sun': '#fbbf24' if dark else '#a16207'}
    def _uses_accent_fill(btn):
        obj = btn.objectName()
        if obj in ('expertSourcePrimaryAction', 'automaticPrimaryAction',
                   'releaseArtifactPrimaryButton', 'settingsSaveButton'):
            return btn.isEnabled()
        if obj in ('workflowModeButton', 'registeredApplicationFilter',
                   'primaryNavigationButton', 'sectionTabButton', 'stageHeader'):
            return btn.isChecked() and btn.isEnabled()
        return False

    for button in window.findChildren(QPushButton) + window.findChildren(QToolButton):
        if button.objectName() == 'sidebarUpdateButton':
            continue  # The updater owns its icon and status glyph.
        if button.objectName() == 'registeredClearSelectionButton':
            # Dismiss selection only; never replace the × with a generic package icon.
            button.setText('×')
            button.setIcon(QIcon())
            button.setIconSize(QSize(0, 0))
            continue
        # Registry filter buttons own category-specific marks; the generic
        # button-icon refresh previously overwrote them with the package mark.
        if button.objectName() == 'registeredApplicationFilter':
            category = button.property('categoryIcon')
            mark = {'all': 'package', 'windows': 'windows-logo',
                    'extension': 'extension-puzzle'}.get(category, 'package')
            filter_color = '#ffffff' if _uses_accent_fill(button) else ('#cbd5e1' if dark else '#334155')
            button.setIcon(icon(mark, filter_color))
            button.setIconSize(QSize(17, 17))
            continue
        # Stage progress is a pure numeric indicator: never inject the generic
        # package icon, including during theme changes or navigation refresh.
        if button.objectName() in ('dashboardHeaderRefresh', 'dashboardHeaderSettings'):
            name = ('refresh' if button.objectName() == 'dashboardHeaderRefresh' else 'settings')
            button.setText('')
            button.setIcon(icon(name, '#cbd5e1' if dark else '#334155'))
            button.setIconSize(QSize(20, 20))
            continue
        if button.objectName() == 'expertSourceNext':
            # The arrow is part of the one-line label; no auto-icon or doubled glyph.
            button.setIcon(QIcon())
            button.setIconSize(QSize(0, 0))
            continue
        if button.objectName() in ('expertStageProgressDot', 'expertStageCard', 'releaseTaskCard'):
            button.setIcon(QIcon())
            button.setIconSize(QSize(0, 0))
            continue
        if button is getattr(window, 'theme_toggle', None):
            name = 'sun'
        else:
            name = action_name(button.text() or button.toolTip())
        icon_color = '#ffffff' if _uses_accent_fill(button) else palette.get(name, base)
        button.setIcon(icon(name, icon_color, badge=False))
        button.setIconSize(QSize(21, 21))
        text = button.text()
        if text == '← Ana Sayfaya dön':
            button.setProperty('navigationOnly', True)
            button.setText('Ana Sayfaya dön')
        for prefix in ('⚙ ', '☷ '):
            if text.startswith(prefix):
                button.setText(text[len(prefix):])
    for key, name in {'Kurulum dosyası oluştur': 'package', 'Yeni sürüm hazırla': 'upload',
                      'Hazır paketi kontrol et': 'verify', 'Önceki işlemler': 'history'}.items():
        if key in getattr(window, 'automatic_action_cards', {}):
            window.automatic_action_cards[key].setIcon(icon(name, palette.get(name, base), badge=False))
    from PySide6.QtWidgets import QLabel
    fact_color = '#94B8DF' if dark else '#245FA8'
    for label in window.findChildren(QLabel, 'expertSourceFactIcon'):
        glyph = label.property('factGlyph')
        if glyph:
            label.setPixmap(icon(glyph, fact_color).pixmap(14, 14))
    kind_color = '#cbd5e1' if dark else '#334155'
    for label in window.findChildren(QLabel, 'registeredApplicationKind'):
        mark = label.property('kindIcon')
        if mark:
            label.setPixmap(icon(mark, kind_color).pixmap(16, 16))
    from navigation_icons import apply_navigation_icons
    apply_navigation_icons(window)
