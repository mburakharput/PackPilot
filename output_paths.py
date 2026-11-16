"""Persistable user-facing TEST output destinations; never use temporary checkouts."""
import os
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


def default_output(app, desktop=None):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,70}', app):
        raise ValueError('Geçersiz uygulama kimliği')
    return (Path(desktop) if desktop is not None else desktop_path()) / 'Package-Pilotage-Ciktilar' / app


def output_location(app, custom=None, desktop=None):
    return Path(custom).expanduser().resolve() if custom else default_output(app, desktop)
