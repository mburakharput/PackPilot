"""Multi-ecosystem smart build cache with composite SHA-256 keys, quota, and locks.

Prevents stale EXE reuse by binding every cache entry to source SHA-256,
lockfile SHA-256, compiler/tool versions, architecture, profile, safe env,
packaging settings, framework version, and feature flags.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import re
import os
import tempfile
from typing import Any

from packpilot_core.errors import CacheError
from packpilot_core.models import CacheEntry
from packpilot_core.services.security_service import streaming_sha256
from packpilot_core.storage import locked_json_update, read_json_safe
from packpilot_core.modules.path_safety import reject_reparse_path


def _digest(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


SUPPORTED_ECOSYSTEMS = frozenset({
    'python', 'pip', 'cargo', 'npm', 'pnpm', 'yarn', 'bun', 'electron',
    'nuget', 'maven', 'gradle', 'cmake', 'ninja', 'vcpkg', 'conan', 'go', 'flutter',
})


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def compute_cache_key(
    *,
    ecosystem: str,
    source_sha256: str,
    lockfile_sha256: str = '',
    tool_versions: dict[str, str] | None = None,
    architecture: str = 'x64',
    profile: str = 'release',
    safe_env: dict[str, str] | None = None,
    package_settings: dict[str, Any] | None = None,
    framework_version: str = '',
    features: tuple[str, ...] | list[str] = (),
) -> str:
    eco = str(ecosystem).casefold()
    if eco not in SUPPORTED_ECOSYSTEMS:
        raise CacheError('Desteklenmeyen önbellek ekosistemi: ' + str(ecosystem))
    if not _digest(source_sha256) or (lockfile_sha256 != '' and not _digest(lockfile_sha256)):
        raise CacheError('Kaynak veya kilit dosyası SHA-256 özeti geçersiz.')
    payload = {
        'ecosystem': eco,
        'source_sha256': source_sha256,
        'lockfile_sha256': lockfile_sha256,
        'tool_versions': dict(sorted((tool_versions or {}).items())),
        'architecture': architecture,
        'profile': profile,
        'safe_env': dict(sorted((safe_env or {}).items())),
        'package_settings': package_settings or {},
        'framework_version': framework_version,
        'features': sorted(set(features)),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    return hashlib.sha256(raw).hexdigest()


class SmartBuildCache:
    """Quota-enforced, cross-process locked, integrity-verified build cache."""

    def __init__(self, cache_root: str | Path, *, max_bytes: int = 2 * 1024**3):
        self.root = reject_reparse_path(Path(cache_root).expanduser().absolute(), allow_missing=True)
        self.root.mkdir(parents=True, exist_ok=True)
        self.index_path = self.root / 'cache-index.json'
        self.max_bytes = int(max_bytes)
        if self.max_bytes <= 0:
            raise CacheError("Önbellek kotası pozitif olmalı.")

    @staticmethod
    def _entries(data):
        if not isinstance(data, dict) or (data and (data.get("schema") != 1 or not isinstance(data.get("entries"), dict))):
            raise CacheError("Geçersiz önbellek dizini.")
        data["schema"] = 1
        return data.setdefault("entries", {})

    def _index(self) -> dict[str, Any]:
        data = read_json_safe(self.index_path, default={'schema': 1, 'entries': {}})
        self._entries(data)
        return data

    def _owned_path(self, key, item):
        """Only the exact v2 layout is owned; never trust paths from the index."""
        if not _digest(key) or not isinstance(item, dict) or item.get('key') != key:
            return None
        eco = item.get('ecosystem')
        if not isinstance(eco, str) or eco not in SUPPORTED_ECOSYSTEMS or not isinstance(item.get('path'), str):
            return None
        expected = self.root / 'objects-v2' / eco / key / 'artifact'
        if item['path'] != str(expected):
            return None
        try:
            path = reject_reparse_path(expected, allow_missing=True)
            if path.exists() and (not path.is_file() or path.stat().st_nlink != 1):
                return None
            return path
        except (ValueError, OSError):
            return None

    def _delete_owned(self, key, item):
        path = self._owned_path(key, item)
        if path is not None and path.is_file():
            path.unlink()

    def put_verified_artifact(
        self, *, key: str, ecosystem: str, artifact_path: str | Path,
        architecture: str = 'x64', profile: str = 'release',
        verified: bool = True, metadata: dict[str, Any] | None = None,
    ) -> CacheEntry:
        eco = str(ecosystem).casefold()
        if verified is not True or not _digest(key) or eco not in SUPPORTED_ECOSYSTEMS:
            raise CacheError('Doğrulanmış çıktı, güvenli ekosistem ve tam SHA-256 anahtarı gerekli.')
        src = reject_reparse_path(Path(artifact_path).expanduser().absolute())
        if not src.is_file() or src.stat().st_nlink != 1:
            raise CacheError('Önbelleğe alınacak çıktı dosyası bulunamadı.')
        digest = streaming_sha256(src)
        size = src.stat().st_size
        if size > self.max_bytes:
            raise CacheError('Çıktı boyutu önbellek disk kotasını aşıyor.')
        dest = self.root / 'objects-v2' / eco / key / 'artifact'
        now = _utc_now()
        record = dict(key=key, ecosystem=eco, path=str(dest), artifact_sha256=digest,
                      size_bytes=size, created_at=now, last_used_at=now, architecture=architecture,
                      profile=profile, verified=True, metadata=metadata or {})
        def update(cur):
            entries = self._entries(cur)
            if self._owned_path(key, record) is None:
                raise CacheError('Önbellek hedef yolu güvenli değil.')
            dest.parent.mkdir(parents=True, exist_ok=True)
            if self._owned_path(key, record) is None:
                raise CacheError('Önbellek hedef yolu güvenli değil.')
            tmp = None
            try:
                with tempfile.NamedTemporaryFile(dir=dest.parent, prefix='.cache-', delete=False) as f:
                    tmp = Path(f.name)
                    with src.open('rb') as stream:
                        shutil.copyfileobj(stream, f)
                    f.flush()
                    os.fsync(f.fileno())
                if tmp.stat().st_size != size or streaming_sha256(tmp) != digest:
                    raise CacheError('Önbellek kopyası bütünlük kontrolünden geçemedi.')
                if self._owned_path(key, record) is None:
                    raise CacheError('Önbellek hedefi değişti.')
                os.replace(tmp, dest)
                tmp = None
                entries[key] = record
                self._evict_if_needed(entries, protect=key)
                cur['schema'] = 1
                return cur
            finally:
                if tmp is not None:
                    tmp.unlink(missing_ok=True)
        locked_json_update(self.index_path, update)
        return CacheEntry(key=key, ecosystem=eco, artifact_sha256=digest, size_bytes=size,
                          created_at=now, last_used_at=now, architecture=architecture,
                          profile=profile, verified=True, metadata=metadata or {})

    def _size(self, key, item):
        path = self._owned_path(key, item)
        return path.stat().st_size if path is not None and path.is_file() else 0

    def _evict_if_needed(self, entries, *, protect=None):
        total = sum(self._size(k, v) for k, v in entries.items())
        for key, item in sorted(entries.items(), key=lambda kv: str(kv[1].get('last_used_at', '')) if isinstance(kv[1], dict) else ''):
            if total <= self.max_bytes:
                break
            if key == protect:
                continue
            size = self._size(key, item)
            self._delete_owned(key, item)
            entries.pop(key, None)
            total -= size

    def get_verified_artifact(self, key: str) -> Path | None:
        result = None
        def update(cur):
            nonlocal result
            entries = self._entries(cur)
            item = entries.get(key)
            path = self._owned_path(key, item)
            if path is None or not path.is_file() or item.get('verified') is not True:
                entries.pop(key, None)
                return cur
            try:
                valid = (_digest(item.get('artifact_sha256')) and
                         path.stat().st_size == item.get('size_bytes') and
                         streaming_sha256(path) == item['artifact_sha256'])
            except (OSError, ValueError):
                valid = False
            if not valid:
                self._delete_owned(key, item)
                entries.pop(key, None)
            else:
                item['last_used_at'] = _utc_now()
                result = path
            return cur
        locked_json_update(self.index_path, update)
        return result

    def stats(self):
        entries = self._index()['entries']
        owned = {k: v for k, v in entries.items() if self._owned_path(k, v) is not None}
        return {'entry_count': len(owned), 'total_bytes': sum(self._size(k,v) for k,v in owned.items()),
                'max_bytes': self.max_bytes, 'ecosystems': sorted({e['ecosystem'] for e in owned.values()})}

    def clear(self, *, ecosystem: str | None = None) -> int:
        removed = 0
        def update(cur):
            nonlocal removed
            entries = self._entries(cur)
            for key, item in list(entries.items()):
                if ecosystem and (not isinstance(item, dict) or item.get('ecosystem') != ecosystem.casefold()):
                    continue
                self._delete_owned(key, item)
                entries.pop(key, None)
                removed += 1
            return cur
        locked_json_update(self.index_path, update)
        return removed
