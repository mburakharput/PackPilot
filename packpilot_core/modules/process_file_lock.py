"""Advisory cross-process lock for cooperating local PackPilot writers.

The lock file remains on disk: deleting it would let another process lock a
new inode while a waiter still owns the old one. OS closes release the lock.
"""
import os
import stat
import time
from contextlib import contextmanager
from pathlib import Path

from packpilot_core.modules.path_safety import reject_reparse_path


@contextmanager
def exclusive_state_lock(path, *, timeout=15):
    path = Path(path).absolute()
    reject_reparse_path(path, allow_missing=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_name(path.name + '.lock')
    reject_reparse_path(lock, allow_missing=True)
    fd = os.open(lock, os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_BINARY', 0), 0o600)
    acquired = False
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError('Durum kilidi normal bir dosya değil')
        reject_reparse_path(lock)
        current = lock.stat()
        if (info.st_dev, info.st_ino) != (current.st_dev, current.st_ino) or current.st_nlink != 1:
            raise ValueError('Durum kilidi açılırken değişti')
        deadline = time.monotonic() + timeout
        while True:
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
                break
            except OSError as exc:
                if time.monotonic() >= deadline:
                    raise TimeoutError('PackPilot durum dosyası başka bir işlem tarafından kullanılıyor') from exc
                time.sleep(0.05)
        reject_reparse_path(lock)
        current = lock.stat()
        if (info.st_dev, info.st_ino) != (current.st_dev, current.st_ino) or current.st_nlink != 1:
            raise ValueError('Durum kilidi beklerken değişti')
        reject_reparse_path(path, allow_missing=True)
        yield
    finally:
        try:
            if acquired:
                os.lseek(fd, 0, os.SEEK_SET)
                if os.name == 'nt':
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)
