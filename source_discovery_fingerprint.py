"""Conservative content fingerprint for reusing *read-only* source discovery.

Never use this for signing, publishing or build integrity: fresh backend
source-copy, SHA-256 and test receipts remain mandatory.
"""
from pathlib import Path
from hashlib import sha256


def local_fingerprint(source, *, max_files=2500, max_bytes=200_000_000):
    """Return SHA-256 of a bounded local source, or None when unsafe/unknown."""
    try:
        root = Path(source)
        if root.is_symlink() or not root.exists():
            return None
        if root.is_file():
            files = [root]
            base = root.parent
        elif root.is_dir():
            files = []
            for path in root.rglob('*'):
                if path.is_symlink():
                    return None
                if path.is_file():
                    files.append(path)
                    if len(files) > max_files:
                        return None
            base = root
        else:
            return None
        digest = sha256()
        total = 0
        for item in sorted(files):
            if item.is_symlink():
                return None
            size = item.stat().st_size
            total += size
            if total > max_bytes:
                return None
            digest.update(str(item.relative_to(base)).encode('utf-8'))
            digest.update(b'\0')
            with item.open('rb') as handle:
                for block in iter(lambda: handle.read(1024 * 1024), b''):
                    digest.update(block)
        return digest.hexdigest()
    except (OSError, ValueError, UnicodeError):
        return None
