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


def find_matching_key(config_path, app, trusted_fingerprint):
    """Find exactly one locally configured private key matching an independent pin.

    No new keys are generated or enrolled here. A missing/ambiguous key requires
    an interactive selection; paths outside the configured directory are ignored.
    """
    from signing_manager import inspect_key
    if not isinstance(trusted_fingerprint, str) or not re.fullmatch(r'[0-9a-f]{64}', trusted_fingerprint):
        raise SigningError('Bağımsız Ed25519 güven parmak izi gerekli')
    directory = _safe_folder(key_directory(config_path))
    if not directory.is_dir():
        return None
    matches = []
    # Traverse only real directories beneath the configured root. Never follow
    # symlinks or Windows junctions/reparse points into another location.
    # Bounds protect the UI from unexpectedly huge/deep directory trees.
    max_depth = 12
    max_entries = 10000
    examined = 0
    pending = [(directory, 0)]
    while pending:
        folder, depth = pending.pop()
        try:
            entries = sorted(folder.iterdir(), key=lambda p: p.name.casefold())
        except OSError as exc:
            raise SigningError(f'Anahtar alt klasörü okunamadı: {folder}') from exc
        for path in entries:
            examined += 1
            if examined > max_entries:
                raise SigningError('Anahtar klasöründe çok fazla dosya var; daha dar bir klasör seçin')
            try:
                stat = path.lstat()
                is_link = path.is_symlink() or bool(getattr(stat, 'st_file_attributes', 0) & 0x400)
                is_junction = getattr(path, 'is_junction', lambda: False)()
                if is_link or is_junction:
                    continue
                if path.is_dir():
                    if depth >= max_depth:
                        raise SigningError('Anahtar klasörleri çok derin; daha dar bir klasör seçin')
                    pending.append((path, depth + 1))
                    continue
                if not path.is_file() or path.suffix.lower() not in ('.key', '.pem', '.hex'):
                    continue
                if inspect_key(path)['fingerprint'] == trusted_fingerprint:
                    matches.append(path)
            except SigningError as exc:
                # Invalid/private-key-looking files are ignored, but traversal
                # limits must not silently become a false 'key not found'.
                if 'çok derin' in str(exc) or 'çok fazla' in str(exc):
                    raise
                continue
            except (OSError, ValueError):
                continue
    if len(matches) > 1:
        raise SigningError('Kayıtlı klasörde birden fazla eşleşen özel anahtar var; elle seçin')
    return str(matches[0].absolute()) if matches else None
