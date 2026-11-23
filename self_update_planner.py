"""Fail-closed, read-only update selection for PackPilot's own installed files.

This is a proposal, NEVER an installation or publication authorization. Binary
replacement remains blocked until the separate Windows updater is accepted.
"""
from __future__ import annotations

import hashlib
import os
import stat
from pathlib import Path

from delta_update import MAX_FILE_BYTES, MAX_FILE_COUNT, safe_relative_path

_ALLOWED_RESOURCE_ROOTS = frozenset({'resources', 'translations', 'themes'})
_ALLOWED_RESOURCE_SUFFIXES = frozenset({
    '.txt', '.json', '.css', '.svg', '.png', '.jpg', '.jpeg', '.ico',
    '.qm', '.qss', '.webp',
})
# Runtime and installation identity are *never* changed by resource delta.
_RUNTIME_SUFFIXES = frozenset({'.exe', '.dll', '.pyd', '.py', '.pyc', '.ps1', '.bat', '.cmd'})


def _inventory(root: str | Path) -> dict[str, dict]:
    base = Path(root).absolute()
    if not base.is_dir() or base.is_symlink():
        raise ValueError('Sürüm klasörü güvenli veya erişilebilir değil')
    result: dict[str, dict] = {}
    seen = set()
    # No dereferencing links or traversing junctions (Windows reparse points).
    for current, dirs, files in os.walk(base, topdown=True, followlinks=False):
        for name in dirs + files:
            p = Path(current) / name
            attributes = getattr(p.lstat(), 'st_file_attributes', 0)
            if p.is_symlink() or (attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT if hasattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT') else False):
                raise ValueError('Sürüm içinde bağlantı veya reparse noktası var')
        for name in files:
            p = Path(current) / name
            if not p.is_file():
                raise ValueError('Sürüm içinde normal dosya olmayan öğe var')
            relative = p.relative_to(base).as_posix()
            safe_relative_path(relative)
            folded = relative.casefold()
            if folded in seen:
                raise ValueError('Windows dosya yolu çakışması')
            seen.add(folded)
            # Stream instead of reading large binaries into memory.
            h = hashlib.sha256()
            size = 0
            with p.open('rb') as stream:
                while block := stream.read(1024 * 1024):
                    size += len(block)
                    h.update(block)
            result[relative] = {'sha256': h.hexdigest(), 'size': size}
    return result


def _is_resource(path: str) -> bool:
    p = Path(path)
    return (len(p.parts) >= 2 and p.parts[0] in _ALLOWED_RESOURCE_ROOTS
            and p.suffix.lower() in _ALLOWED_RESOURCE_SUFFIXES)


def plan_self_update(installed_snapshot: str | Path, target_snapshot: str | Path) -> dict:
    """Compare two independent frozen snapshots, returning a non-authorizing plan.

    Content identity must still be reverified by the signed updater at install.
    This preview cannot be promoted to release approval or trust evidence.
    """
    installed = Path(installed_snapshot).absolute()
    target = Path(target_snapshot).absolute()
    if (installed == target or installed in target.parents or target in installed.parents):
        raise ValueError('Eski ve yeni sürüm klasörleri bağımsız olmalı')
    before = _inventory(installed)
    after = _inventory(target)
    names = sorted(before.keys() | after.keys(), key=lambda p: (p.casefold(), p))
    changes = []
    for name in names:
        old = before.get(name)
        new = after.get(name)
        if old == new:
            continue
        changes.append({'path': name, 'operation': 'added' if old is None else 'deleted' if new is None else 'modified',
                        'old_sha256': old['sha256'] if old else None,
                        'new_sha256': new['sha256'] if new else None,
                        'new_size': new['size'] if new else None})
    resource_compatible = bool(changes) and len(changes) <= MAX_FILE_COUNT and all(
        row['operation'] == 'modified' and _is_resource(row['path'])
        and row['new_size'] <= MAX_FILE_BYTES for row in changes)
    # The existing resource delta doesn't support installing/removing files,
    # executable replacement, or changes to runtime libraries.
    if not changes:
        strategy, reason = 'no-change', 'İki sürümün dosyaları aynı'
    elif resource_compatible:
        strategy, reason = 'resource-delta-candidate', 'Yalnızca izinli mevcut kaynak dosyaları değişmiş'
    else:
        strategy, reason = 'full-setup-required', 'Çalıştırılabilir dosya, yeni/silinen dosya veya delta kapsamı dışında değişiklik var'
    return {'schema': 'packpilot-self-update-plan-v1', 'strategy': strategy,
            'reason': reason, 'changed_files': changes,
            'changed_count': len(changes), 'install_authorized': False,
            'publish_authorized': False,
            'binary_patch_install_enabled': False}
