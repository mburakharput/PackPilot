"""Atomic, symlink-safe, cross-process locked storage helpers for PackPilot."""
from __future__ import annotations

import json
import os
import stat
from contextlib import contextmanager
from pathlib import Path
import tempfile
from typing import Any, Callable

from packpilot_core.modules.path_safety import reject_reparse_path
from packpilot_core.modules.process_file_lock import exclusive_state_lock


def _stamp(info):
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError('Durum/kanıt dosyası normal ve tek bağlantılı olmalı.')
    # On Windows st_ctime is the creation time, which can differ between a path
    # lookup and an open handle after an atomic replace; identity, size and mtime remain.
    ctime = 0 if os.name == 'nt' else info.st_ctime_ns
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, ctime)


def regular_file_stamp(path, *, allow_missing=False):
    target = reject_reparse_path(Path(path).expanduser().absolute(), allow_missing=allow_missing)
    try:
        return _stamp(target.lstat())
    except FileNotFoundError:
        if allow_missing:
            return None
        raise


@contextmanager
def open_stable_regular(path):
    """Open a normal single-link file and reject replacement/mutation during read.

    OS-level no-follow where available and pre/post identity checks strengthen
    cooperating local writers; this is not a filesystem sandbox.
    """
    target = reject_reparse_path(Path(path).expanduser().absolute())
    before = regular_file_stamp(target)
    fd = os.open(target, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0)
                 | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NONBLOCK', 0))
    with os.fdopen(fd, 'rb') as stream:
        if _stamp(os.fstat(stream.fileno())) != before or regular_file_stamp(target) != before:
            raise ValueError('Durum/kanıt dosyası açılırken değişti.')
        yield stream
        if _stamp(os.fstat(stream.fileno())) != before or regular_file_stamp(target) != before:
            raise ValueError('Durum/kanıt dosyası okunurken değişti.')


def atomic_write_bytes(path: str | Path, data: bytes, *, max_bytes: int = 16 * 1024 * 1024) -> Path:
    """Atomically write bytes with fsync, rejecting reparse points and symlinks."""
    if not isinstance(data, (bytes, bytearray)) or len(data) > max_bytes:
        raise ValueError('Yazılacak veri boyutu geçersiz veya sınırı aşıyor.')
    target = reject_reparse_path(Path(path).expanduser().absolute(), allow_missing=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    reject_reparse_path(target.parent)
    before = regular_file_stamp(target, allow_missing=True)
    parent = target.parent.stat()
    parent_identity = (parent.st_dev, parent.st_ino)
    tmp_path: Path | None = None
    tmp_stamp = None
    try:
        with tempfile.NamedTemporaryFile(
            mode='wb', prefix='.pp-', suffix='.tmp', dir=target.parent, delete=False
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            # Windows may publish the final write timestamp only when the
            # write handle closes. Bind identity/size first, then timestamps.
            written = _stamp(os.fstat(handle.fileno()))
        tmp_stamp = regular_file_stamp(tmp_path)
        if tmp_stamp[:3] != written[:3]:
            tmp_stamp = None
            raise ValueError('Geçici durum dosyası kapatılırken değişti.')
        reject_reparse_path(target.parent)
        current_parent = target.parent.stat()
        if ((current_parent.st_dev, current_parent.st_ino) != parent_identity
                or regular_file_stamp(target, allow_missing=True) != before):
            raise ValueError('Durum dosyası yazılırken değişti; üzerine yazılmadı.')
        if regular_file_stamp(tmp_path) != tmp_stamp:
            raise ValueError('Geçici durum dosyası değişti.')
        os.replace(tmp_path, target)
        tmp_path = None
        return target
    finally:
        if tmp_path is not None:
            # If the parent was swapped, do not delete an unrelated temp name.
            try:
                reject_reparse_path(target.parent)
                current_parent = target.parent.stat()
                if ((current_parent.st_dev, current_parent.st_ino) == parent_identity
                        and tmp_stamp is not None and regular_file_stamp(tmp_path, allow_missing=True) == tmp_stamp):
                    tmp_path.unlink(missing_ok=True)
            except (OSError, ValueError):
                pass


def atomic_write_json(path: str | Path, payload: Any, *, max_bytes: int = 8 * 1024 * 1024) -> Path:
    raw = (json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + '\n').encode('utf-8')
    return atomic_write_bytes(path, raw, max_bytes=max_bytes)


def read_json_safe(path: str | Path, *, default: Any = None, max_bytes: int = 8 * 1024 * 1024) -> Any:
    target = reject_reparse_path(Path(path).expanduser().absolute(), allow_missing=True)
    before = regular_file_stamp(target, allow_missing=True)
    if before is None:
        return default
    if before[2] > max_bytes:
        raise ValueError('JSON kayıt dosyası boyut sınırını aşıyor.')
    with open_stable_regular(target) as stream:
        raw = stream.read(max_bytes + 1)
    if len(raw) > max_bytes or regular_file_stamp(target) != before:
        raise ValueError('JSON kayıt dosyası değişti veya boyut sınırını aşıyor.')
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('JSON durum kaydında yinelenen alan var.')
            result[key] = value
        return result
    def invalid_constant(value):
        raise ValueError('JSON durum kaydı sonlu olmayan sayı içeriyor.')
    result = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=unique, parse_constant=invalid_constant)
    json.dumps(result, allow_nan=False)  # Also reject floating-point overflow.
    return result


def locked_json_update(
    path: str | Path,
    updater: Callable[[dict[str, Any]], dict[str, Any]],
    *,
    timeout: float = 10.0,
) -> dict[str, Any]:
    """Perform a cross-process locked, atomic read-modify-write on a JSON object."""
    target = reject_reparse_path(Path(path).expanduser().absolute(), allow_missing=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    lock_path = target.parent / ('.' + target.name + '.lock')
    with exclusive_state_lock(lock_path, timeout=timeout):
        before = regular_file_stamp(target, allow_missing=True)
        current = read_json_safe(target, default={})
        if not isinstance(current, dict):
            raise ValueError('JSON durum kaydı nesne değil; üzerine yazılmadı.')
        updated = updater(dict(current))
        if not isinstance(updated, dict):
            raise ValueError('JSON güncelleme sonucu sözlük olmalı.')
        if regular_file_stamp(target, allow_missing=True) != before:
            raise ValueError('JSON durum kaydı güncelleme sırasında değişti; üzerine yazılmadı.')
        atomic_write_json(target, updated)
        return updated
