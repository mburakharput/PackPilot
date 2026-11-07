"""Mini uygulama rozetleri ve isteğe bağlı logo yükleme yardımcıları."""
from __future__ import annotations
import hashlib
import json
import re
from pathlib import Path

WINDOWS_COLORS = ['#355c7d', '#33658a', '#3f72af', '#2f6690', '#4b6587', '#6c5ce7']
EXTENSION_COLORS = ['#0f9d58', '#f4b400', '#1a73e8', '#db4437', '#00897b', '#8e24aa']
PROJECT_LOGOS = Path(__file__).resolve().parent / 'assets' / 'project-logos'
LOGO_SOURCES = json.loads((PROJECT_LOGOS / 'sources.json').read_text(encoding='utf-8'))


def badge_initials(name: str) -> str:
    text = re.sub(r'[^0-9A-Za-zÇĞİÖŞÜçğıöşü]+', ' ', str(name)).strip()
    if not text:
        return 'U'
    parts = [p for p in text.split() if p]
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    compact = parts[0]
    return compact[:2].upper()


def badge_color(project_id: str, kind: str = 'windows') -> str:
    palette = EXTENSION_COLORS if kind == 'extension' else WINDOWS_COLORS
    digest = hashlib.blake2s(project_id.encode('utf-8'), digest_size=2).digest()
    index = int.from_bytes(digest, 'big') % len(palette)
    return palette[index]


def load_logo_icon(logo_path: str | None):
    if not logo_path:
        return None
    path = Path(logo_path)
    if not path.is_file():
        return None
    from PySide6.QtGui import QIcon
    icon = QIcon(str(path))
    return None if icon.isNull() else icon


def make_app_icon(name: str, project_id: str, *, kind: str = 'windows', logo_path: str | None = None, size: int = 18):
    from PySide6.QtCore import Qt, QRectF
    from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
    icon = load_logo_icon(logo_path)
    if icon is not None:
        return icon
    source = LOGO_SOURCES.get(project_id)
    if source:
        original = load_logo_icon(PROJECT_LOGOS / source['file'])
        if original is not None:
            return original
    from visual_identity import PROJECT_ICONS, icon as project_icon
    if project_id in PROJECT_ICONS:
        colors = ['#60A5FA', '#2DD4BF', '#FBBF24', '#A78BFA', '#FB7185']
        color = colors[int.from_bytes(hashlib.blake2s(project_id.encode(), digest_size=2).digest(), 'big') % len(colors)]
        return project_icon(PROJECT_ICONS[project_id], color)
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    background = QColor(badge_color(project_id, kind))
    painter.setBrush(background)
    painter.setPen(Qt.PenStyle.NoPen)
    rect = QRectF(0.5, 0.5, size - 1.0, size - 1.0)
    path = QPainterPath()
    path.addRoundedRect(rect, 5, 5)
    painter.drawPath(path)
    painter.setPen(QPen(QColor(255, 255, 255, 36), 1))
    painter.drawPath(path)
    font = QFont('Segoe UI', max(7, int(size * 0.38)))
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(Qt.GlobalColor.white)
    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, badge_initials(name))
    painter.end()
    return QIcon(pixmap)
