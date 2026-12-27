"""Mini uygulama rozetleri ve isteğe bağlı logo yükleme yardımcıları."""
from __future__ import annotations
import hashlib
import re
from pathlib import Path

WINDOWS_COLORS = ['#355c7d', '#33658a', '#3f72af', '#2f6690', '#4b6587', '#6c5ce7']
EXTENSION_COLORS = ['#0f9d58', '#f4b400', '#1a73e8', '#db4437', '#00897b', '#8e24aa']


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


_LOGO_CACHE = {}


def _normalized_logo_pixmap(path: Path, canvas_size: int = 128):
    """Load the largest frame of an icon, trim faint transparent borders, and
    center it smoothly on a uniform square canvas for consistent sharpness."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImageReader, QPainter, QPixmap
    try:
        stat = path.stat()
        key = (str(path), stat.st_mtime_ns, stat.st_size, canvas_size)
    except OSError:
        return None
    cached = _LOGO_CACHE.get(key)
    if cached is not None:
        return cached
    reader = QImageReader(str(path))
    best_img = None
    best_area = 0
    count = reader.imageCount()
    if count and count > 1:
        for frame in range(count):
            if reader.jumpToImage(frame):
                candidate = reader.read()
                if not candidate.isNull():
                    area = candidate.width() * candidate.height()
                    if area > best_area:
                        best_area = area
                        best_img = candidate
    else:
        candidate = reader.read()
        if not candidate.isNull():
            best_img = candidate
    if best_img is None or best_img.isNull():
        return None
    if best_img.hasAlphaChannel():
        w, h = best_img.width(), best_img.height()
        step = 2 if max(w, h) > 96 else 1
        xs, ys = [], []
        for y in range(0, h, step):
            for x in range(0, w, step):
                if best_img.pixelColor(x, y).alpha() > 48:
                    xs.append(x)
                    ys.append(y)
        if xs and ys:
            x0, x1 = max(0, min(xs) - 1), min(w - 1, max(xs) + 1)
            y0, y1 = max(0, min(ys) - 1), min(h - 1, max(ys) + 1)
            if (x1 - x0) > w * 0.25 and (y1 - y0) > h * 0.25:
                best_img = best_img.copy(x0, y0, x1 - x0 + 1, y1 - y0 + 1)
    raw = QPixmap.fromImage(best_img)
    scaled = raw.scaled(
        canvas_size, canvas_size,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    )
    canvas = QPixmap(canvas_size, canvas_size)
    canvas.fill(Qt.GlobalColor.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    painter.drawPixmap(
        (canvas_size - scaled.width()) // 2,
        (canvas_size - scaled.height()) // 2,
        scaled,
    )
    painter.end()
    if len(_LOGO_CACHE) > 128:
        _LOGO_CACHE.clear()
    _LOGO_CACHE[key] = canvas
    return canvas


def load_logo_icon(logo_path: str | None):
    if not logo_path:
        return None
    path = Path(logo_path)
    if not path.is_file():
        return None
    from PySide6.QtGui import QIcon
    pixmap = _normalized_logo_pixmap(path)
    if pixmap is not None and not pixmap.isNull():
        return QIcon(pixmap)
    icon = QIcon(str(path))
    return None if icon.isNull() else icon


def make_app_icon(name: str, project_id: str, *, kind: str = 'windows', logo_path: str | None = None, size: int = 18):
    from PySide6.QtCore import Qt, QRectF
    from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap
    icon = load_logo_icon(logo_path)
    if icon is not None:
        return icon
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
