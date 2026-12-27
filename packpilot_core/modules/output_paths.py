"""Persistable user-facing TEST output destinations; never use temporary checkouts."""
import os
import json
import re
import sys
from pathlib import Path


def desktop_path():
    if sys.platform == 'win32':
        try:
            import ctypes
            from ctypes import wintypes
            buffer = ctypes.create_unicode_buffer(32768)
            # CSIDL_DESKTOPDIRECTORY respects OneDrive/known-folder redirection.
            result = ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buffer)
            if result == 0 and buffer.value:
                return Path(buffer.value)
        except (AttributeError, OSError, ValueError):
            pass
    return Path.home() / 'Desktop'


DEFAULT_OUTPUT_FOLDER = 'PackPilotEXE'
OUTPUT_PREFERENCES = Path.home() / '.package-pilotage' / 'build-output.json'


def configured_output_root(path=None, *, require_existing=False):
    """Single user-selected output root shared by GUI, queue and CLI.

    Missing preferences retain the existing Desktop default. Reject malformed
    records rather than silently redirecting finished artifacts.
    """
    location = Path(path) if path is not None else OUTPUT_PREFERENCES
    try:
        data = json.loads(location.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None
    except (ValueError, OSError) as exc:
        raise ValueError('Derleme çıktı hedefi ayarı okunamadı') from exc
    if not isinstance(data, dict) or data.get('schema') != 1:
        raise ValueError('Derleme çıktı hedefi ayarı geçersiz')
    raw = data.get('directory')
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError('Derleme çıktı hedefi ayarı eksik')
    # A build-output folder is disposable. Deleting it must not prevent the
    # application from starting or make a stale absolute path authoritative.
    # Preserve the preference on disk so the user can reselect/recreate it;
    # the missing target is treated as unconfigured for *new* jobs only.
    selected = Path(raw).expanduser()
    if selected.is_symlink() or selected.is_junction():
        raise ValueError('Çıktı yolu simgesel bağlantı/junction içeremez')
    if not selected.exists():
        from local_source_prepare import _path_has_link_component
        if _path_has_link_component(selected):
            raise ValueError('Çıktı yolu simgesel bağlantı/junction içeremez')
        if require_existing:
            raise ValueError('Kaydedilmiş ortak çıktı klasörüne erişilemiyor')
        return None
    return validate_output_root(raw)


def startup_output_root():
    """Best-effort display-only target for constructing the desktop window.

    A missing/deleted or corrupt OUTPUT preference must never crash startup.
    Actual builds still call strict configured_output_root() and fail closed on
    malformed/linked destinations. No directory is created during startup.
    """
    try:
        return configured_output_root()
    except (OSError, ValueError):
        return None


def validate_output_root(directory):
    """A real, user-writable directory, not a root or linked/special path."""
    path = Path(directory).expanduser()
    if not path.is_absolute() or not path.exists() or not path.is_dir():
        raise ValueError('Var olan mutlak bir derleme çıktı klasörü seçin')
    if path == Path(path.anchor) or path == Path.home():
        raise ValueError('Disk kökü veya kullanıcı ana klasörü çıktı hedefi olamaz')
    from local_source_prepare import _path_has_link_component
    if _path_has_link_component(path):
        raise ValueError('Çıktı yolu simgesel bağlantı/junction içeremez')
    try:
        # The shared lexical walk already checks each existing component for
        # reparse points. Keep the path lexical: Windows final-path lookup may
        # return ACCESS_DENIED for writable sandbox temporary roots.
        resolved = Path(os.path.abspath(path))
        writable = os.access(resolved, os.W_OK)
    except OSError as exc:
        raise ValueError('Derleme output klasörüne erişilemiyor') from exc
    if not writable:
        raise ValueError('Derleme çıktı klasörüne yazılamıyor')
    return resolved



def create_output_directory(parent, name):
    """Create exactly one child folder; never silently reuse an old folder.

    A failed validation removes only the empty directory created by this call.
    Selecting the new directory as the build target remains a separate save.
    """
    name = str(name)
    if (name != name.strip() or not name or name in ('.', '..') or name.endswith(('.', ' '))
            or any(ch in name for ch in '/\\:<>|?*\x00')
            or any(ord(ch) < 32 for ch in name)
            or re.fullmatch(r'(?i:(con|prn|aux|nul|com[1-9]|lpt[1-9]))(?:\..*)?', name)):
        raise ValueError('Geçerli ve tek parça bir klasör adı yazın')
    base = Path(parent).expanduser()
    if not base.is_absolute() or not base.is_dir():
        raise ValueError('Var olan bir üst klasör seçin')
    # Reject junctions / symlinks on the parent, before making any changes.
    from local_source_prepare import _path_has_link_component
    if _path_has_link_component(base):
        raise ValueError('Üst klasör bağlantı/junction içeremez')
    folder = base / name
    folder.mkdir(exist_ok=False)
    try:
        return validate_output_root(folder)
    except (OSError, ValueError):
        folder.rmdir()
        raise


def save_output_root(directory, path=None):
    """Atomic save, no credentials; caller explicitly approves directory."""
    from recovery_storage import write
    selected = validate_output_root(directory)
    target = Path(path) if path is not None else OUTPUT_PREFERENCES
    target.parent.mkdir(parents=True, exist_ok=True)
    write(target, {'schema': 1, 'directory': str(selected)})
    return selected


def default_output(app, desktop=None):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,70}', app):
        raise ValueError('Geçersiz uygulama kimliği')
    if desktop is None:
        selected = configured_output_root()
        if selected is not None:
            return selected
    return (Path(desktop) if desktop is not None else desktop_path()) / DEFAULT_OUTPUT_FOLDER / app


def output_location(app, custom=None, desktop=None):
    # A saved global target is authoritative over legacy per-application paths.
    if desktop is None:
        selected = configured_output_root()
        if selected is not None:
            return selected
    return Path(custom).expanduser().resolve() if custom else default_output(app, desktop)
