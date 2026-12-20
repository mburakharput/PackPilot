"""Fail-closed content identity for explicitly selected local folders and ZIPs.

This records a *bounded immutable identity*, not a build sandbox. A source that
changes between observation and queue execution is rejected. GitHub identities
must come from a separately pinned and verified checkout; branch labels do not
prove content identity.
"""
from __future__ import annotations

import hashlib
import os
import stat
from pathlib import Path

MAX_FILES = 10000
MAX_BYTES = 1_000_000_000


class UnsafeSource(ValueError):
    pass


def _safe_component(path: Path):
    """Check every parent for symlink/junction, including the candidate itself."""
    for item in (path, *path.parents):
        if item.is_symlink() or getattr(item, 'is_junction', lambda: False)():
            raise UnsafeSource('Kaynak yolu sembolik bağlantı veya junction içeriyor')


def source_content_identity(source, *, max_files=MAX_FILES, max_bytes=MAX_BYTES):
    """SHA-256 of paths, contents and file type, bounded and checked for changes.

    Supports regular files (including ZIP archives) or a regular directory.
    No excluded subdirectories: even metadata changes invalidate reuse.
    """
    root = Path(source).absolute()
    _safe_component(root)
    if not root.exists() or not (root.is_dir() or root.is_file()):
        raise UnsafeSource('Kaynak dosyası veya klasörü bulunamadı')
    if type(max_files) is not int or max_files < 1 or type(max_bytes) is not int or max_bytes < 1:
        raise UnsafeSource('Kaynak tarama sınırları geçersiz')
    digest = hashlib.sha256()
    digest.update(b"PackPilot-source-tree-v2\0")
    total, count = 0, 0
    pending = [(root, b'.')]
    while pending:
        current, relative = pending.pop()
        _safe_component(current)
        try:
            before = current.lstat()
            if stat.S_ISDIR(before.st_mode):
                children = sorted(current.iterdir(), key=lambda p: p.name)
                digest.update(b'D\0' + len(relative).to_bytes(8, 'big') + relative)
                for child in reversed(children):
                    pending.append((child, relative + b'/' + os.fsencode(child.name)))
                after = current.lstat()
            elif stat.S_ISREG(before.st_mode):
                count += 1
                total += before.st_size
                if count > max_files or total > max_bytes:
                    raise UnsafeSource('Kaynak doğrulama dosya veya boyut sınırını aşıyor')
                digest.update(b'F\0' + len(relative).to_bytes(8, 'big') + relative + before.st_size.to_bytes(8, 'big'))
                with current.open('rb') as stream:
                    while True:
                        block = stream.read(1024 * 1024)
                        if not block:
                            break
                        digest.update(block)
                after = current.lstat()
            else:
                raise UnsafeSource('Kaynakta desteklenmeyen dosya türü var')
            if (before.st_ino, before.st_dev, before.st_size, before.st_mtime_ns) != (
                after.st_ino, after.st_dev, after.st_size, after.st_mtime_ns):
                raise UnsafeSource('Kaynak tarama sırasında değiştirildi')
        except (OSError, UnicodeError) as exc:
            raise UnsafeSource('Kaynak güvenli biçimde okunamadı') from exc
    return digest.hexdigest()
