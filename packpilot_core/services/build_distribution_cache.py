"""Whole-distribution build cache (separate from the single-artifact dependency cache).

A cached distribution is a directory whose every file (relative path, size,
SHA-256) is recorded in a manifest. A hit re-verifies the complete tree: a
missing, modified or extra file rejects the entry. Only files inside the cache
root are ever deleted. Production use stays gated by ``production_cache_allowed``.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
from typing import Any

from packpilot_core.errors import CacheError
from packpilot_core.services.build_cache import SUPPORTED_ECOSYSTEMS, _digest
from packpilot_core.modules.path_safety import reject_reparse_path

CACHE_SCHEMA = 2
KIND_DISTRIBUTION = 'distribution'
MAX_FILES = 20000
SAFE_ENV_ALLOWED = frozenset({'CARGO_BUILD_TARGET', 'RUSTFLAGS', 'NODE_ENV', 'GOOS', 'GOARCH', 'CGO_ENABLED',
                              'PYTHONHASHSEED', 'SOURCE_DATE_EPOCH', 'CMAKE_BUILD_TYPE', 'CMAKE_GENERATOR',
                              'CMAKE_GENERATOR_PLATFORM', 'DOTNET_CONFIGURATION', 'DOTNET_RUNTIME_IDENTIFIER'})

# Production reuse is enabled only for (adapter, adapter_version) recipes that passed
# a real Windows acceptance run. None have yet; real acceptance is a Stage 13 item.
VERIFIED_PRODUCTION_RECIPES: frozenset[tuple[str, str]] = frozenset()

REQUIRED_CONTEXT = (
    'ecosystem', 'original_source_sha256', 'source_transform_sha256', 'target_version', 'lockfile_sha256',
    'compiler_version', 'toolchain_versions', 'architecture', 'target_triple', 'profile', 'features',
    'framework_version', 'build_script_sha256', 'build_parameters', 'package_settings', 'safe_env',
    'release_config', 'adapter', 'adapter_version',
)


def production_cache_allowed(adapter: str, adapter_version: str) -> bool:
    return (str(adapter), str(adapter_version)) in VERIFIED_PRODUCTION_RECIPES


def compute_distribution_key(context: dict[str, Any]) -> str:
    """Key over the complete build context; every field is mandatory."""
    if not isinstance(context, dict):
        raise CacheError('Derleme bağlamı sözlük olmalı.')
    missing = [name for name in REQUIRED_CONTEXT if name not in context]
    if missing:
        raise CacheError('Derleme bağlamı eksik: ' + ', '.join(missing))
    if str(context['ecosystem']).casefold() not in SUPPORTED_ECOSYSTEMS:
        raise CacheError('Desteklenmeyen önbellek ekosistemi.')
    for name in ('original_source_sha256', 'source_transform_sha256', 'build_script_sha256'):
        if not _digest(context[name]):
            raise CacheError('Geçersiz SHA-256: ' + name)
    if context['lockfile_sha256'] != '' and not _digest(context['lockfile_sha256']):
        raise CacheError('Geçersiz SHA-256: lockfile_sha256')
    for name in ('target_version', 'architecture', 'target_triple', 'profile', 'adapter', 'adapter_version'):
        if not isinstance(context[name], str) or not context[name]:
            raise CacheError('Derleme bağlamı alanı boş: ' + name)
    for name in ('target_version', 'compiler_version', 'architecture', 'target_triple', 'profile', 'adapter', 'adapter_version'):
        value = context[name]
        if not isinstance(value, str) or not value or len(value) > 512 or any(ord(ch) < 32 for ch in value):
            raise CacheError('Derleme bağlamı metin alanı geçersiz: ' + name)
    if not isinstance(context['framework_version'], str) or len(context['framework_version']) > 512:
        raise CacheError('Framework sürüm alanı geçersiz.')
    versions = context['toolchain_versions']
    if (not isinstance(versions, dict) or len(versions) > 64
            or any(not isinstance(k, str) or not isinstance(v, str) or len(k) > 128 or len(v) > 128
                   for k, v in versions.items())):
        raise CacheError('Araç zinciri sürüm haritası geçersiz.')
    features = context['features']
    if (not isinstance(features, (list, tuple, set)) or len(features) > 256
            or any(not isinstance(value, str) or len(value) > 256 or any(ord(ch) < 32 for ch in value)
                   for value in features)):
        raise CacheError('Derleme özellikleri güvenli liste biçiminde değil.')
    parameters = context['build_parameters']
    if (not isinstance(parameters, (list, tuple)) or len(parameters) > 512
            or any(not isinstance(value, str) or len(value) > 4096 or any(ord(ch) < 32 for ch in value)
                   for value in parameters)):
        raise CacheError('Derleme parametreleri güvenli liste biçiminde değil.')
    for name in ('package_settings', 'release_config'):
        if not isinstance(context[name], dict) or len(context[name]) > 256:
            raise CacheError('Derleme bağlamı nesnesi geçersiz: ' + name)
    env = context['safe_env']
    if (not isinstance(env, dict) or set(env) - SAFE_ENV_ALLOWED
            or any(not isinstance(k, str) or not isinstance(v, str) or len(v) > 8192
                   or any(ord(ch) < 32 for ch in v) for k, v in env.items())):
        raise CacheError('Önbellek anahtarında güvensiz ortam değişkeni.')
    payload = {'schema': CACHE_SCHEMA, 'kind': KIND_DISTRIBUTION}
    for name in REQUIRED_CONTEXT:
        value = context[name]
        if name == 'features':
            value = sorted(set(value))
        payload[name] = value
    try:
        raw = json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    except (TypeError, ValueError) as exc:
        raise CacheError('Derleme bağlamı JSON olarak serileştirilemedi.') from exc
    if len(raw) > 1024 * 1024:
        raise CacheError('Derleme bağlamı boyut sınırını aşıyor.')
    return hashlib.sha256(raw).hexdigest()


def _safe_relative(name: str) -> str:
    path = PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or not path.parts or '\\' in name or ':' in name:
        raise CacheError('Güvensiz dağıtım dosya yolu: ' + name)
    return path.as_posix()


def inventory(root: Path) -> dict[str, dict[str, Any]]:
    """Use the same Windows-safe, stable inventory as the portable delivery gate."""
    from packpilot_core.modules.portable_exe_support import distribution_inventory
    try:
        rows = distribution_inventory(root)
    except (OSError, ValueError) as exc:
        raise CacheError('Dağıtım envanteri güvenli değil: ' + str(exc)) from exc
    if not rows or len(rows) > MAX_FILES:
        raise CacheError('Dağıtım boş veya dosya sayısı sınırı aşıldı.')
    return {row['path']: {'size': row['size'], 'sha256': row['sha256']} for row in rows}


class DistributionCache:
    """Serialized local candidate cache. Production reuse remains explicitly gated.

    All cooperating readers/writers and quota maintenance share one lock. Paths
    are checked again at each operation; hostile same-user filesystem races are
    not an isolation boundary. Uncertain entries are retained, never followed.
    """
    def __init__(self, cache_root: str | Path, *, max_bytes: int = 4 * 1024**3):
        self.root = reject_reparse_path(Path(cache_root).expanduser().absolute(), allow_missing=True)
        self.root.mkdir(parents=True, exist_ok=True)
        self.base = self.root / 'distributions-v2'
        reject_reparse_path(self.base, allow_missing=True)
        self.base.mkdir(exist_ok=True)
        self._base_identity = self._identity()
        self.max_bytes = int(max_bytes)
        if self.max_bytes <= 0:
            raise CacheError('Önbellek kotası pozitif olmalı.')

    def _identity(self):
        try:
            base = reject_reparse_path(self.base)
            info = base.stat()
            if not base.is_dir():
                raise ValueError('Dizin gerekli')
            return info.st_dev, info.st_ino
        except (ValueError, OSError) as exc:
            raise CacheError('Önbellek kökü güvenli değil.') from exc

    def _check_base(self):
        if self._identity() != self._base_identity:
            raise CacheError('Önbellek kökü değişti; işlem durduruldu.')

    @contextmanager
    def _guard(self):
        from process_file_lock import exclusive_state_lock
        self._check_base()
        with exclusive_state_lock(self.base / '.distribution-cache', timeout=60):
            self._check_base()
            yield

    def _entry_dir(self, key):
        if not _digest(key):
            raise CacheError('Geçersiz önbellek anahtarı.')
        self._check_base()
        return self.base / key

    def _manifest(self, dest):
        from packpilot_core.storage import read_json_safe
        reject_reparse_path(dest)
        manifest = read_json_safe(dest / 'manifest.json', max_bytes=16*1024*1024)
        if (not isinstance(manifest, dict) or manifest.get('schema') != CACHE_SCHEMA
                or manifest.get('key') != dest.name or not isinstance(manifest.get('files'), dict)
                or not manifest['files'] or len(manifest['files']) > MAX_FILES
                or not production_cache_allowed(manifest.get('adapter'), manifest.get('adapter_version'))):
            raise CacheError('Manifest geçersiz veya tarif yetkisiz.')
        for rel, row in manifest['files'].items():
            _safe_relative(rel)
            if (not isinstance(row, dict) or type(row.get('size')) is not int or row['size'] < 0
                    or not _digest(row.get('sha256'))):
                raise CacheError('Manifest dosya kaydı geçersiz.')
        if (type(manifest.get('total_bytes')) is not int or manifest['total_bytes'] != sum(r['size'] for r in manifest['files'].values())):
            raise CacheError('Manifest boyutu geçersiz.')
        entrypoint = manifest.get('entrypoint')
        if entrypoint is not None:
            if not isinstance(entrypoint, str) or _safe_relative(entrypoint) != entrypoint or entrypoint not in manifest['files']:
                raise CacheError('Manifest giriş dosyası geçersiz.')
        return manifest

    def _remove(self, dest):
        self._check_base()
        if dest.parent != self.base or not _digest(dest.name):
            raise CacheError('Önbellek dışı silme engellendi.')
        if not os.path.lexists(dest):
            return False
        # Never descend into a reparse point, including nested junctions.
        try:
            reject_reparse_path(dest)
            for current, dirs, files in os.walk(dest, followlinks=False, onerror=lambda e: (_ for _ in ()).throw(e)):
                for name in dirs + files:
                    reject_reparse_path(Path(current) / name)
            self._check_base()
            reject_reparse_path(dest)
            shutil.rmtree(dest)
            return True
        except (ValueError, OSError):
            # Keep suspicious entries quarantined in place, not silently deleted.
            return False

    def put(self, key: str, source_dir: str | Path, *, verified: bool, adapter: str, adapter_version: str,
            entrypoint: str | None = None) -> dict:
        if verified is not True:
            raise CacheError('Yalnız doğrulanmış dağıtım önbelleğe alınır.')
        if not production_cache_allowed(adapter, adapter_version):
            raise CacheError('Bu derleme tarifi üretim önbelleği için doğrulanmış değil.')
        rows = inventory(Path(source_dir))
        if entrypoint is not None and (not isinstance(entrypoint, str) or _safe_relative(entrypoint) != entrypoint
                                       or entrypoint not in rows or not entrypoint.casefold().endswith('.exe')):
            raise CacheError('Dağıtım giriş EXE yolu envanterle eşleşmiyor.')
        total = sum(row['size'] for row in rows.values())
        if total > self.max_bytes:
            raise CacheError('Dağıtım boyutu önbellek kotasını aşıyor.')
        with self._guard():
            dest = self._entry_dir(key)
            if os.path.lexists(dest):
                existing = self._get(key)
                if existing is not None:
                    if self._manifest(dest)['files'] != rows:
                        raise CacheError('Aynı bağlam için farklı dağıtım; önbellek kullanılmadı.')
                    return {'key': key, 'files': len(rows), 'total_bytes': total}
                if os.path.lexists(dest):
                    raise CacheError('Şüpheli önbellek kaydı karantinada.')
            tmp = Path(tempfile.mkdtemp(dir=self.base, prefix='.new-'))
            try:
                from packpilot_core.storage import open_stable_regular, atomic_write_json
                for rel in rows:
                    target = tmp / 'payload' / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with open_stable_regular(Path(source_dir).absolute() / rel) as source, target.open('xb') as out:
                        shutil.copyfileobj(source, out, length=1024*1024)
                if inventory(tmp / 'payload') != rows or inventory(Path(source_dir)) != rows:
                    raise CacheError('Önbellek kopyası bütünlük kontrolünden geçemedi.')
                manifest = {'schema': CACHE_SCHEMA, 'key': key, 'files': rows,
                    'total_bytes': total, 'created_at': time.time(), 'adapter': adapter, 'adapter_version': adapter_version}
                if entrypoint is not None:
                    manifest['entrypoint'] = entrypoint
                atomic_write_json(tmp / 'manifest.json', manifest, max_bytes=16*1024*1024)
                self._check_base()
                reject_reparse_path(tmp)
                reject_reparse_path(dest, allow_missing=True)
                if os.path.lexists(dest):
                    raise CacheError('Önbellek hedefi değişti.')
                os.replace(tmp, dest)
                tmp = None
            finally:
                if tmp is not None:
                    self._check_base()
                    reject_reparse_path(tmp)
                    shutil.rmtree(tmp)
            self._evict()
        return {'key': key, 'files': len(rows), 'total_bytes': total}

    def _get(self, key):
        dest = self._entry_dir(key)
        if not os.path.lexists(dest):
            return None
        try:
            manifest = self._manifest(dest)
            if inventory(dest / 'payload') != manifest['files']:
                raise CacheError('Dağıtım manifestle uyuşmuyor.')
        except (OSError, ValueError, CacheError):
            self._remove(dest)
            return None
        return dest / 'payload'

    def get(self, key: str) -> Path | None:
        """Inspect a candidate. Production consumers must independently stage/recheck it."""
        with self._guard():
            return self._get(key)

    def stage(self, key: str, destination: str | Path) -> dict[str, Any] | None:
        """Copy a verified cache entry into a fresh caller-owned work directory.

        The cache lock remains held while files are copied and both source and
        destination inventories are compared. The destination must be new and
        outside the cache root; no cache path is returned as a mutable build input.
        """
        from packpilot_core.storage import open_stable_regular
        from packpilot_core.modules.path_safety import reject_reparse_path
        dest = Path(destination).expanduser().absolute()
        if dest.exists() or os.path.lexists(dest):
            raise CacheError('Önbellek kopyalama hedefi önceden mevcut.')
        if dest.is_relative_to(self.root):
            raise CacheError('Önbellek girdisi kendi kökü içine kopyalanamaz.')
        reject_reparse_path(dest.parent)
        with self._guard():
            payload = self._get(key)
            if payload is None:
                return None
            manifest = self._manifest(payload.parent)
            dest.mkdir(parents=False, exist_ok=False)
            try:
                for rel in sorted(manifest['files']):
                    source = payload / rel
                    target = dest / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with open_stable_regular(source) as stream, target.open('xb') as output:
                        shutil.copyfileobj(stream, output, length=1024 * 1024)
                if inventory(dest) != manifest['files'] or inventory(payload) != manifest['files']:
                    raise CacheError('Önbellek staging kopyası bütünlük kontrolünden geçemedi.')
                return {'path': dest, 'entrypoint': manifest.get('entrypoint'),
                        'file_count': len(manifest['files']), 'total_bytes': manifest['total_bytes']}
            except Exception:
                try:
                    reject_reparse_path(dest)
                    for current, dirs, files in os.walk(dest, followlinks=False):
                        for name in dirs + files:
                            reject_reparse_path(Path(current) / name)
                    shutil.rmtree(dest)
                except (OSError, ValueError):
                    pass
                raise

    def discard(self, key: str) -> None:
        with self._guard():
            self._remove(self._entry_dir(key))

    def _entries(self):
        self._check_base()
        return [(child.name, child) for child in sorted(self.base.iterdir())
                if _digest(child.name) and os.path.lexists(child)]

    def entries(self):
        with self._guard():
            return iter(self._entries())

    def _sizes(self):
        rows = []
        for key, child in self._entries():
            try:
                manifest = self._manifest(child)
                actual = inventory(child / 'payload')
                if actual != manifest['files']:
                    raise CacheError('Önbellek içeriği değişti.')
                rows.append((child.stat().st_mtime_ns, key, manifest['total_bytes']))
            except (OSError, ValueError, CacheError):
                if not self._remove(child):
                    raise CacheError('Şüpheli kayıt güvenle temizlenemedi; kota bilinmiyor.')
        return rows

    def total_bytes(self) -> int:
        with self._guard():
            return sum(r[2] for r in self._sizes())

    def _evict(self):
        rows = self._sizes()
        total = sum(r[2] for r in rows)
        removed = 0
        for _, key, size in sorted(rows):
            if total <= self.max_bytes:
                break
            if not self._remove(self._entry_dir(key)):
                raise CacheError('Kota kaydı güvenle temizlenemedi.')
            total -= size
            removed += 1
        return removed

    def evict(self) -> int:
        with self._guard():
            return self._evict()

    def clear(self) -> int:
        with self._guard():
            return sum(self._remove(child) for _, child in self._entries())
