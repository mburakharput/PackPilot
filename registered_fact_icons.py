"""Brand-correct fact glyphs for the selected application card only."""
from functools import lru_cache
from pathlib import Path

ASSETS = Path(__file__).resolve().parent / 'assets'

# Official-style four-pane Windows mark (rather than a computer monitor).
WINDOWS_MARK = (
    '<path d="M2 5.5 10.8 4v7.4H2zM12.4 3.7 22 2v9.4h-9.6z'
    'M2 13h8.8v7.4L2 19zM12.4 13H22v9l-9.6-1.6z"/>'
)
# A compact original fingerprint outline, matching PackPilot line icons.
FINGERPRINT = (
    '<path d="M4 13v-1a8 8 0 0 1 16 0v2"/>'
    '<path d="M7 15v-3a5 5 0 0 1 10 0v5"/>'
    '<path d="M10 19v-7a2 2 0 0 1 4 0v8"/>'
    '<path d="M4 16c0 2 .6 3.7 1.8 5M7 19l.8 3M17 20l-.3 2M20 17l-.5 4"/>'
)
EXTENSION = '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M9 3v6H3m6 0h5m1 0h6M9 15v6"/>'

@lru_cache(maxsize=32)
def fact_pixmap(kind: str, dark: bool, size: int = 15):
    from PySide6.QtCore import QByteArray, Qt
    from PySide6.QtGui import QPixmap, QPainter
    from PySide6.QtSvg import QSvgRenderer
    color = '#aabbd2' if dark else '#53657c'
    if kind == 'github-brand':
        # The project ships GitHub's actual Octocat asset in both themes.
        asset = ASSETS / ('github-light.png' if dark else 'github-dark.png')
        return QPixmap(str(asset)).scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    shape = WINDOWS_MARK if kind == 'windows' else FINGERPRINT if kind == 'fingerprint' else EXTENSION
    fill = color if kind == 'windows' else 'none'
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<g fill="{fill}" stroke="{color}" stroke-width="1.7" '
           f'stroke-linecap="round" stroke-linejoin="round">{shape}</g></svg>')
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    QSvgRenderer(QByteArray(svg.encode('utf-8'))).render(painter)
    painter.end()
    return pixmap
