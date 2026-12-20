"""Existing paths on Windows hosts that deny final-handle name queries.

The fallback never follows links: every component must exist and expose readable
attributes, and every reparse point is rejected. It does not grant file access.
"""
import os
import stat
import unicodedata
from pathlib import Path, PurePosixPath, PureWindowsPath

WINDOWS = os.name == 'nt'

SENSITIVE_COMPONENTS = frozenset({
    '.aws', '.ssh', '.gnupg', '.git-credentials', 'credentials', 'credential',
    'secrets', 'secret', 'private_keys', 'private-keys', 'certificates',
})
SENSITIVE_FILENAMES = frozenset({
    '.npmrc', '.pypirc', '.netrc', '.git-credentials', 'credentials.json',
    'service-account.json', 'token.json', 'secrets.json', 'id_rsa', 'id_ed25519',
})
SENSITIVE_SUFFIXES = frozenset({'.key', '.pfx', '.p12'})


def normalize_relative_parts(value):
    """Normalize an untrusted file/ZIP path before applying upload policy."""
    raw = unicodedata.normalize('NFKC', str(value)).replace('\\', '/')
    windows = PureWindowsPath(raw)
    posix = PurePosixPath(raw)
    if not raw or '\x00' in raw or windows.is_absolute() or windows.drive or posix.is_absolute():
        raise ValueError('Kaynak yolu güvenli değil.')
    parts = tuple(part for part in raw.split('/') if part not in ('', '.'))
    if not parts or any(part == '..' or ':' in part for part in parts):
        raise ValueError('Kaynak yolu güvenli değil.')
    return tuple(unicodedata.normalize('NFKC', part).casefold() for part in parts)


def validate_upload_relative_path(value):
    """Reject sensitive path components across all source representations."""
    parts = normalize_relative_parts(value)
    if any(part in SENSITIVE_COMPONENTS or part in SENSITIVE_FILENAMES or
           part.startswith('.env') for part in parts):
        raise ValueError('Hassas kaynak yolu gönderimi engellendi.')
    if PurePosixPath(parts[-1]).suffix.casefold() in SENSITIVE_SUFFIXES:
        raise ValueError('Hassas kaynak yolu gönderimi engellendi.')
    return parts


def validate_upload_location(value):
    """Apply the relative path policy to an absolute local path or ZIP name."""
    raw = unicodedata.normalize('NFKC', str(value)).replace('\\', '/')
    windows = PureWindowsPath(raw)
    posix = PurePosixPath(raw)
    if windows.is_absolute() or windows.drive or posix.is_absolute():
        if windows.drive:
            raw = raw[len(windows.drive.replace('\\', '/')):]
        raw = raw.lstrip('/')
    return validate_upload_relative_path(raw)


def has_reparse_or_link(path):
    path = Path(path)
    info = path.lstat()
    attributes = getattr(info, 'st_file_attributes', 0)
    reparse = getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400)
    return (path.is_symlink() or getattr(path, 'is_junction', lambda: False)()
            or bool(attributes & reparse))


def reject_reparse_path(path, *, allow_missing=False):
    """Fail closed if any existing absolute path component is a reparse point.

    This check is for trusted API consumers that accept full paths (registry,
    profiles and source discovery), where no root/relative pair is available.
    """
    candidate = Path(path).expanduser()
    if not candidate.is_absolute():
        raise ValueError('Mutlak yol gerekli.')
    candidate = Path(os.path.abspath(candidate))
    parts = candidate.parts
    current = Path(parts[0])
    for part in parts[1:]:
        current = current / part
        try:
            if has_reparse_or_link(current):
                raise ValueError('Yeniden yönlendirilmiş yol engellendi.')
        except FileNotFoundError:
            if allow_missing:
                return candidate
            raise ValueError('Yol bileşeni bulunamadı.')
        except OSError as exc:
            raise ValueError('Yol bileşeni güvenle denetlenemedi.') from exc
    return candidate


def reject_reparse_components(root, relative):
    """Reject links and reparse points in root ancestors and every path part."""
    root = Path(root).absolute()
    rel = Path(str(relative).replace('\\', '/'))
    normalize_relative_parts(relative)
    if rel.is_absolute() or '..' in rel.parts:
        raise ValueError('Kaynak yolu güvenli değil.')
    for component in (*reversed(root.parents), root):
        try:
            if has_reparse_or_link(component):
                raise ValueError('Yeniden yönlendirilmiş kaynak dizini engellendi.')
        except FileNotFoundError:
            raise ValueError('Kaynak dizini bulunamadı.')
    cursor = root
    for part in rel.parts:
        if part in ('', '.'):
            continue
        cursor = cursor / part
        try:
            if has_reparse_or_link(cursor):
                raise ValueError('Yeniden yönlendirilmiş kaynak yolu engellendi.')
        except FileNotFoundError:
            return root.joinpath(*rel.parts)
    return cursor


def resolve_existing(path):
    path = Path(path).expanduser()
    try:
        return path.resolve(strict=True)
    except PermissionError as exc:
        if not WINDOWS or getattr(exc, 'winerror', None) != 5:
            raise
        # GetFinalPathNameByHandle can be denied even when ordinary directory
        # attributes and contents are readable. Only a wholly link-free absolute
        # path can be established without that API; all other cases fail closed.
        absolute = Path(os.path.abspath(path))
        for component in (*reversed(absolute.parents), absolute):
            info = component.lstat()  # Missing or unreadable components still fail.
            attributes = getattr(info, 'st_file_attributes', None)
            if attributes is None:
                raise exc
            if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                raise ValueError('Yol bileşeninde Windows yeniden yönlendirme noktası reddedildi') from exc
        return absolute
