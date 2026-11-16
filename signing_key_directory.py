"""Central private key directory, trusted fingerprint-preserving relocation.

Config is kept in the existing local signing registry; no key material is
persisted in settings or sent to a build workspace.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

from signing_manager import SigningError, _config, _atomic_write, inspect_key
import json


def key_directory(config_path):
    config = Path(config_path).expanduser()
    value = _config(config).get('key_directory')
    return Path(value).expanduser() if value else config.parent / 'private-signing-keys'


def _safe_folder(folder):
    folder = Path(folder).expanduser().absolute()
    if folder.is_symlink():
        raise SigningError('Anahtar klasörü sembolik bağlantı olamaz')
    for parent in [folder, *folder.parents]:
        if parent.exists() and parent.is_symlink():
            raise SigningError('Anahtar klasörü bağlantı üzerinden seçilemez')
    return folder


def centralize_keys(config_path, directory):
    """Stage verified copies, atomically switch registry, then remove originals.

    Existing source keys are never removed before the registry commits.
    An orphan or ambiguous destination stops the entire relocation.
    Failed staging keeps all original paths and key bytes intact.
    """
    registry = Path(config_path).expanduser()
    destination = _safe_folder(directory)
    cfg = _config(registry)
    keys = cfg.get('keys', {})
    if not isinstance(keys, dict):
        raise SigningError('Anahtar kayıtları geçersiz')
    if not destination.exists():
        destination.mkdir(parents=True, exist_ok=True)
    if not destination.is_dir():
        raise SigningError('Anahtar klasörü geçersiz')
    if destination.is_symlink():
        raise SigningError('Anahtar klasörü bağlantı olamaz')
    staged = []
    plan = []
    old_paths = []
    try:
        for app, rec in keys.items():
            if not isinstance(app, str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}', app):
                raise SigningError('Geçersiz uygulama kimliği; anahtarlar taşınmadı')
            if not isinstance(rec, dict) or not isinstance(rec.get('path'), str):
                raise SigningError('Kayıtlı imza anahtar yolu geçersiz')
            old = Path(rec['path']).expanduser()
            if not old.is_file() or old.is_symlink():
                raise SigningError(f'{app}: eski anahtar eksik veya bağlantı; taşıma yapılmadı')
            info = inspect_key(old)
            if info['fingerprint'] != rec.get('fingerprint'):
                raise SigningError(f'{app}: eski anahtar parmak izi uyuşmuyor')
            new = destination / (app + '.key')
            pub = destination / (app + '.pub.pem')
            if old.resolve() == new.resolve():
                plan.append((app, new, None, None))
                continue
            if any((p.exists() or p.is_symlink()) for p in (new, pub)):
                raise SigningError(f'{app}: hedefte anahtar zaten var; üzerine yazılmadı')
            # Restrict creation to new files; preserve existing key permissions.
            with new.open('xb') as stream:
                staged.append(new)
                stream.write(old.read_bytes())
            if os.name == 'posix':
                new.chmod(0o600)
            with pub.open('xb') as stream:
                staged.append(pub)
                stream.write(info['public_pem'])
            if inspect_key(new)['fingerprint'] != rec['fingerprint']:
                raise SigningError(f'{app}: taşınan anahtar doğrulanamadı')
            plan.append((app, new, old, pub))
            old_paths.append(old)
        updated = dict(cfg)
        updated['keys'] = {app: dict(rec) for app, rec in keys.items()}
        updated['key_directory'] = str(destination)
        for app, new, _, _ in plan:
            updated['keys'][app]['path'] = str(new.resolve())
        _atomic_write(registry, (json.dumps(updated, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
        if os.name == 'posix':
            registry.chmod(0o600)
    except Exception:
        for file in reversed(staged):
            file.unlink(missing_ok=True)
        raise
    # Registry is committed; old private material no longer needed. If deletion
    # fails, report remnants rather than invalidate the new trusted registry.
    remnants=[]
    for app, new, old, pub in plan:
        if old is None:
            continue
        try:
            old.unlink()
            old_pub = old.with_suffix('.pub.pem')
            if old_pub.exists() and not old_pub.is_symlink() and old_pub.read_bytes() == pub.read_bytes():
                old_pub.unlink()
        except OSError:
            remnants.append(str(old))
    return {'directory': str(destination), 'moved': len(old_paths), 'remnants': remnants}
