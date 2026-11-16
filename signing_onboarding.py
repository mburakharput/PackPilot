"""Safe first-use Ed25519 signing enrollment for newly added applications.

Never rotates an existing identity. Publishing and updater trust enrollment are
separate operations. This is *not* Windows Authenticode code signing.
"""
from __future__ import annotations

import re
from pathlib import Path

from signing_manager import SigningError, generate_unique_key, inspect_key, key_status


def provision_missing_key(config_path, app, *, key_directory=None):
    """Create an application-specific key only if no identity is enrolled.

    Returns (record, created). A missing private file for an enrolled identity
    is treated as an error, never as permission to silently rotate the key.
    """
    if not isinstance(app, str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}', app):
        raise SigningError('Geçersiz uygulama kimliği')
    config = Path(config_path).expanduser()
    existing = key_status(config, app)
    if existing is not None:
        if not Path(existing['path']).is_file() or Path(existing['path']).is_symlink():
            raise SigningError('Kayıtlı özel anahtar bulunamadı; otomatik değiştirme yasak')
        info = inspect_key(existing['path'])
        if info['fingerprint'] != existing['fingerprint']:
            raise SigningError('Kayıtlı imza parmak izi uyuşmuyor; otomatik değiştirme yasak')
        return existing, False
    from signing_key_directory import key_directory as configured_key_directory
    directory = Path(key_directory).expanduser() if key_directory is not None else configured_key_directory(config)
    if directory.is_symlink():
        raise SigningError('Anahtar dizini sembolik bağlantı olamaz')
    directory.mkdir(parents=True, exist_ok=True)
    dest = directory / (app + '.key')
    if dest.exists() or dest.is_symlink() or dest.with_suffix('.pub.pem').exists():
        raise SigningError('Bu uygulamaya ait kayıt dışı anahtar var; üzerine yazılmadı')
    result = generate_unique_key(config, app, dest)
    return result, True
