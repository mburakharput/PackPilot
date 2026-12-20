"""Bounded local content fingerprint for read-only discovery and identity drafts."""
import os
import stat
from hashlib import sha256
from pathlib import Path

from path_safety import reject_reparse_path


def _snapshot(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def local_fingerprint(source, *, max_files=2500, max_bytes=200_000_000):
    """Return None if the tree cannot be read within the safety limits."""
    try:
        root = reject_reparse_path(Path(source).expanduser().absolute())
        root_info = root.lstat()
        base = root if stat.S_ISDIR(root_info.st_mode) else root.parent
        pending = [(root, root_info)]
        observed = []
        files = []
        total = 0
        reparse = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)
        while pending:
            path, info = pending.pop()
            if getattr(info, 'st_file_attributes', 0) & reparse:
                return None
            observed.append((path, _snapshot(info)))
            if stat.S_ISDIR(info.st_mode):
                with os.scandir(path) as entries:
                    for entry in entries:
                        if len(observed) + len(pending) >= max_files * 2 + 1:
                            return None
                        child = Path(entry.path)
                        pending.append((child, child.lstat()))
            elif stat.S_ISREG(info.st_mode):
                total += info.st_size
                files.append((path, info))
                if len(files) > max_files or total > max_bytes:
                    return None
            else:
                return None

        digest = sha256()
        for path, info in sorted(files):
            relative = path.relative_to(base).as_posix().encode('utf-8')
            digest.update(len(relative).to_bytes(8, 'big'))
            digest.update(relative)
            digest.update(info.st_size.to_bytes(8, 'big'))
            reject_reparse_path(path)
            with path.open('rb') as handle:
                opened = _snapshot(os.fstat(handle.fileno()))
                # Windows may expose different creation times through fstat and lstat.
                if opened[:-1] != _snapshot(info)[:-1]:
                    return None
                remaining = info.st_size
                while remaining:
                    block = handle.read(min(remaining, 1024 * 1024))
                    if not block:
                        return None
                    digest.update(block)
                    remaining -= len(block)
                if handle.read(1) or _snapshot(os.fstat(handle.fileno())) != opened:
                    return None
        if any(_snapshot(path.lstat()) != expected for path, expected in observed):
            return None
        return digest.hexdigest()
    except (OSError, ValueError, OverflowError):
        return None
