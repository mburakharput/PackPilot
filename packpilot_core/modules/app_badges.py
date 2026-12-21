"""Mini uygulama rozetleri ve isteğe bağlı logo yükleme yardımcıları."""
from __future__ import annotations
import hashlib
import re
from pathlib import Path

WINDOWS_COLORS = ['#355c7d', '#33658a', '#3f72af', '#2f6690', '#4b6587', '#6c5ce7']
EXTENSION_COLORS = ['#0f9d58', '#f4b400', '#1a73e8', '#db4437', '#00897b', '#8e24aa']
_TR_SORT_MAP = str.maketrans('çğıİöşüÇĞÖŞÜ', 'cgiiosucgosu')


def app_sort_key(name: str) -> tuple[str, str]:
    text = str(name or '').strip()
    return (text.translate(_TR_SORT_MAP).casefold(), text.casefold())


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


_LOGO_CACHE: dict[tuple[str, int], object] = {}


def _trim_and_normalize_icon(raw_icon, path: Path):
    """Trim outer transparent padding and build sharp multi-size icon variants."""
    from PySide6.QtCore import Qt, QRect, QSize
    from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap

    image = QImage(str(path))
    if image.isNull() or max(image.width(), image.height()) < 64:
        sizes = raw_icon.availableSizes()
        best = max(sizes, key=lambda s: s.width() * s.height()) if sizes else QSize(256, 256)
        side = max(128, min(512, max(best.width(), best.height())))
        image = raw_icon.pixmap(side, side).toImage()
    if image.isNull():
        return raw_icon
    image = image.convertToFormat(QImage.Format.Format_RGBA8888)
    # Scan bounding box on a compact copy if very large, then map back to full-res image.
    width, height = image.width(), image.height()
    scan = image if max(width, height) <= 256 else image.scaled(
        256, 256, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.FastTransformation)
    sw, sh = scan.width(), scan.height()
    min_x, min_y, max_x, max_y = sw, sh, -1, -1
    for y in range(sh):
        for x in range(sw):
            if scan.pixelColor(x, y).alpha() > 16:
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y
    if max_x < min_x or max_y < min_y:
        return raw_icon
    sx, sy = width / sw, height / sh
    rx = max(0, int(min_x * sx))
    ry = max(0, int(min_y * sy))
    rw = min(width - rx, max(1, int((max_x - min_x + 1) * sx + 0.99)))
    rh = min(height - ry, max(1, int((max_y - min_y + 1) * sy + 0.99)))
    cropped = image.copy(QRect(rx, ry, rw, rh))
    result = QIcon()
    for target in (16, 20, 24, 32, 48, 64, 128, 256):
        pad = max(1, round(target * 0.03))
        inner = max(1, target - pad * 2)
        scaled = cropped.scaled(inner, inner, Qt.AspectRatioMode.KeepAspectRatio,
                                Qt.TransformationMode.SmoothTransformation)
        canvas = QPixmap(target, target)
        canvas.fill(Qt.GlobalColor.transparent)
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        dx = (target - scaled.width()) // 2
        dy = (target - scaled.height()) // 2
        painter.drawImage(dx, dy, scaled)
        painter.end()
        result.addPixmap(canvas)
    return result


def load_logo_icon(logo_path: str | None):
    if not logo_path:
        return None
    path = Path(logo_path)
    if not path.is_file():
        return None
    try:
        key = (str(path.resolve()), path.stat().st_mtime_ns)
    except OSError:
        key = None
    if key is not None and key in _LOGO_CACHE:
        return _LOGO_CACHE[key]
    from PySide6.QtGui import QIcon
    icon = QIcon(str(path))
    if icon.isNull():
        return None
    normalized = _trim_and_normalize_icon(icon, path)
    if key is not None:
        _LOGO_CACHE[key] = normalized
    return normalized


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
