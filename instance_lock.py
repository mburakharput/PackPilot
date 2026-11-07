"""Protect the shared queue and history from two desktop instances."""
from pathlib import Path
from PySide6.QtCore import QLockFile


def acquire(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(path))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        raise RuntimeError('Paketleme Merkezi zaten açık veya işlem kilidi doğrulanamıyor. Açık pencereyi kullanın.')
    return lock
