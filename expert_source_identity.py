"""Read-only project icon discovery for Expert Mode source identity."""
from pathlib import Path

ALLOWED = frozenset({'.ico', '.png', '.jpg', '.jpeg', '.webp', '.svg'})
MAX_ICON_BYTES = 5 * 1024 * 1024


def read_icon(path):
    if path.suffix.lower() not in ALLOWED:
        return None
    with path.open('rb') as stream:
        data = stream.read(MAX_ICON_BYTES + 1)
    from github_logo_cache import valid_image
    return data if len(data) <= MAX_ICON_BYTES and valid_image(data, path.suffix) else None


def safe_project_icon(source, *, suggested=None):
    """Only return a safe, existing local project image (never execute source)."""
    raw = Path(source).expanduser()
    if not raw.exists():
        return None
    from local_source_prepare import _path_has_link_component, project_root_for_entry
    from archive_source import is_source_archive
    if _path_has_link_component(raw):
        return None
    if raw.is_file() and is_source_archive(raw):
        return None  # Archives are not extracted just to show an icon.
    directory = raw if raw.is_dir() else project_root_for_entry(raw)
    if not directory.is_dir() or _path_has_link_component(directory):
        return None
    from project_roots import resolve_project_root
    directory = resolve_project_root(directory)
    if suggested is None:
        from package_form_metadata import preview_fields
        suggested = preview_fields(str(directory)).get('icon')
    if not isinstance(suggested, str) or not suggested:
        return None
    candidate = Path(suggested).expanduser()
    if not candidate.is_absolute():
        candidate = directory / candidate
    if candidate.suffix.lower() not in ALLOWED or _path_has_link_component(candidate):
        return None
    try:
        from path_safety import resolve_existing
        base = resolve_existing(directory)
        resolved = resolve_existing(candidate)
        resolved.relative_to(base)
        if not resolved.is_file() or resolved.stat().st_size > MAX_ICON_BYTES:
            return None
    except (OSError, ValueError):
        return None
    return resolved


def source_icon_pixmap(data, logical_size, device_ratio=1.0):
    """Pick an adequate native ICO frame and render at the screen's pixel density."""
    from PySide6.QtCore import QBuffer, QIODevice, QSize, Qt
    from PySide6.QtGui import QImageReader, QPixmap

    buffer = QBuffer()
    buffer.setData(data)
    buffer.open(QIODevice.ReadOnly)
    reader = QImageReader(buffer)
    reader.setDecideFormatFromContent(True)
    image_format = bytes(reader.format()).lower()
    if image_format not in (b'ico', b'png', b'jpeg', b'webp', b'svg'):
        return QPixmap()
    if image_format == b'svg':
        from github_logo_cache import valid_image
        if not valid_image(data, '.svg'):
            return QPixmap()
    target = max(1, round(logical_size * device_ratio))
    if image_format == b'svg':
        reader.setScaledSize(QSize(target, target))
    if image_format == b'ico':
        count = reader.imageCount()
        if not 0 < count <= 64:
            return QPixmap()
        frames = []
        for index in range(count):
            if reader.jumpToImage(index):
                size = reader.size()
                if size.isValid() and 0 < max(size.width(), size.height()) <= 2048:
                    edge = min(size.width(), size.height())
                    frames.append((edge < target, abs(edge - target), index))
        if not frames or not reader.jumpToImage(min(frames)[2]):
            return QPixmap()
    size = reader.size()
    if not size.isValid() or not 0 < max(size.width(), size.height()) <= 2048:
        return QPixmap()
    image = reader.read()
    if image.isNull():
        return QPixmap()
    scaled = image.scaled(QSize(target, target), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    pixmap = QPixmap.fromImage(scaled)
    pixmap.setDevicePixelRatio(device_ratio)
    return pixmap
