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


def read_archive_icon(source):
    """Safely read one validated icon directly from a local ZIP without extracting to disk."""
    import zipfile
    raw = Path(source).expanduser()
    if not raw.is_file() or raw.suffix.lower() != '.zip':
        return None
    from local_source_prepare import _path_has_link_component
    if _path_has_link_component(raw):
        return None
    from github_logo_cache import choose_icon, valid_image
    try:
        with zipfile.ZipFile(raw, 'r') as archive:
            infos = [info for info in archive.infolist()
                     if not info.is_dir() and not (info.flag_bits & 0x1)
                     and 8 <= info.file_size <= MAX_ICON_BYTES
                     and Path(info.filename).suffix.lower() in ALLOWED]
            by_name = {info.filename: info for info in infos}
            selected = choose_icon(list(by_name))
            if not selected:
                return None
            info = by_name[selected]
            with archive.open(info, 'r') as stream:
                data = stream.read(MAX_ICON_BYTES + 1)
            suffix = Path(selected).suffix.lower()
            return data if len(data) <= MAX_ICON_BYTES and valid_image(data, suffix) else None
    except (OSError, zipfile.BadZipFile, ValueError):
        return None


def read_folder_icon(source):
    """Fallback read-only icon scan for local project folders with nested Assets/."""
    import os
    raw = Path(source).expanduser()
    if not raw.exists():
        return None
    from local_source_prepare import _path_has_link_component, project_root_for_entry
    from archive_source import is_source_archive
    if _path_has_link_component(raw) or (raw.is_file() and is_source_archive(raw)):
        return None
    directory = raw if raw.is_dir() else project_root_for_entry(raw)
    if not directory.is_dir() or _path_has_link_component(directory):
        return None
    from project_roots import resolve_project_root
    directory = resolve_project_root(directory)
    skip = {'.git', 'node_modules', 'bin', 'obj', 'dist', 'build', '__pycache__', '.venv', 'venv', 'target'}
    rel_paths = {}
    base_depth = len(directory.parts)
    try:
        for current, dirs, files in os.walk(directory, followlinks=False):
            cur = Path(current)
            if len(cur.parts) - base_depth >= 5:
                dirs[:] = []
            else:
                dirs[:] = [d for d in dirs if d.lower() not in skip and not (cur / d).is_symlink()]
            for filename in files:
                p = cur / filename
                if p.suffix.lower() not in ALLOWED or p.is_symlink():
                    continue
                try:
                    if not (8 <= p.stat().st_size <= MAX_ICON_BYTES):
                        continue
                except OSError:
                    continue
                rel = p.relative_to(directory).as_posix()
                rel_paths[rel] = p
                if len(rel_paths) >= 200:
                    break
            if len(rel_paths) >= 200:
                break
    except OSError:
        return None
    from github_logo_cache import choose_icon
    selected = choose_icon(list(rel_paths))
    if not selected:
        return None
    target = rel_paths[selected]
    if _path_has_link_component(target):
        return None
    return read_icon(target)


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
    render_ratio = max(float(device_ratio or 1.0), 2.0)
    target = max(1, round(logical_size * render_ratio))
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
                    # Always prefer the largest native frame and supersample down smoothly.
                    frames.append((-edge, index))
        if not frames or not reader.jumpToImage(min(frames)[1]):
            return QPixmap()
    size = reader.size()
    if not size.isValid() or not 0 < max(size.width(), size.height()) <= 2048:
        return QPixmap()
    image = reader.read()
    if image.isNull():
        return QPixmap()
    if image_format != b'svg' and image.hasAlphaChannel():
        w, h = image.width(), image.height()
        step = 2 if max(w, h) > 96 else 1
        xs, ys = [], []
        for y in range(0, h, step):
            for x in range(0, w, step):
                if image.pixelColor(x, y).alpha() > 48:
                    xs.append(x)
                    ys.append(y)
        if xs and ys:
            x0, x1 = max(0, min(xs) - 1), min(w - 1, max(xs) + 1)
            y0, y1 = max(0, min(ys) - 1), min(h - 1, max(ys) + 1)
            if (x1 - x0) > w * 0.25 and (y1 - y0) > h * 0.25:
                image = image.copy(x0, y0, x1 - x0 + 1, y1 - y0 + 1)
    scaled = image.scaled(QSize(target, target), Qt.KeepAspectRatio, Qt.SmoothTransformation)
    pixmap = QPixmap.fromImage(scaled)
    pixmap.setDevicePixelRatio(render_ratio)
    return pixmap
