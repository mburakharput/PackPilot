"""Fail-closed identity for a locally prepared, pinned Git checkout.

The expected commit must come from an independently trusted remote/fetch policy.
This module checks local workspace integrity only; it does not authenticate GitHub.
"""
from __future__ import annotations

import hashlib
import os
import re
import stat
import subprocess
from pathlib import Path
from verified_source_snapshot import UnsafeSource, MAX_BYTES, MAX_FILES, _safe_component

_COMMIT = re.compile(r'[0-9a-f]{40}')


def _git(root: Path, *args):
    try:
        result = subprocess.run(['git', '-C', str(root), '-c', 'core.quotepath=false',
                                 *args], check=True, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, timeout=30)
        return result.stdout
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise UnsafeSource('Sabitlenmiş Git checkout doğrulanamadı') from exc


def verified_checkout_identity(root, *, expected_commit, max_files=MAX_FILES, max_bytes=MAX_BYTES):
    """Return content digest for clean tracked files at an independently pinned commit.

    Rejects untracked/modified files, submodules, symbolic links, sparse checkouts,
    nonstandard file modes and directory reparse points. No network requests.
    """
    root = Path(root).absolute()
    _safe_component(root)
    if (not root.is_dir() or not isinstance(expected_commit, str)
            or not _COMMIT.fullmatch(expected_commit)):
        raise UnsafeSource('Güvenilir sabitlenmiş commit gerekli')
    gitdir = root / '.git'
    _safe_component(gitdir)
    if not gitdir.is_dir():
        raise UnsafeSource('Git meta verisi gerçek klasör olmalı')
    top = _git(root, 'rev-parse', '--show-toplevel').decode('utf-8', errors='strict').strip()
    if Path(top).absolute() != root:
        raise UnsafeSource('Checkout kökü farklı veya iç içe Git deposu')
    head = _git(root, 'rev-parse', '--verify', 'HEAD').decode('ascii').strip()
    if head != expected_commit:
        raise UnsafeSource('Git HEAD sabitlenmiş commit ile uyuşmuyor')
    if _git(root, 'status', '--porcelain=v1', '-z', '--untracked-files=all'):
        raise UnsafeSource('Git çalışma ağacı temiz değil')
    if _git(root, 'ls-files', '--others', '--ignored', '--exclude-standard', '-z'):
        raise UnsafeSource('Checkout Git tarafından yok sayılan dosya içeriyor')
    if _git(root, 'ls-files', '--others', '--exclude-standard', '-z'):
        raise UnsafeSource('Checkout izlenmeyen dosya içeriyor')
    index = _git(root, 'ls-files', '--stage', '-z').split(b'\0')
    entries = []
    for line in index:
        if not line:
            continue
        try:
            meta, path_bytes = line.split(b'\t', 1)
            mode, object_id, stage = meta.split(b' ')
        except ValueError as exc:
            raise UnsafeSource('Git indeks biçimi geçersiz') from exc
        if mode not in (b'100644', b'100755') or stage != b'0':
            raise UnsafeSource('Git symlink, submodule veya çatışmalı indeks reddedildi')
        relative = os.fsdecode(path_bytes)
        parts = Path(relative).parts
        if not parts or Path(relative).is_absolute() or any(p in ('.', '..') for p in parts):
            raise UnsafeSource('Git dosya yolu güvenli değil')
        path = root.joinpath(*parts)
        _safe_component(path)
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode):
            raise UnsafeSource('Git çalışma dosyası normal dosya değil')
        entries.append((path_bytes, path, before))
    if len(entries) > max_files:
        raise UnsafeSource('Git dosya sayısı sınırı aşıldı')
    digest = hashlib.sha256(b'PackPilot-pinned-git-tree-v1\0' + head.encode('ascii'))
    total = 0
    for relative, path, before in entries:
        total += before.st_size
        if total > max_bytes:
            raise UnsafeSource('Git kaynak boyutu sınırı aşıldı')
        digest.update(len(relative).to_bytes(8, 'big') + relative + before.st_size.to_bytes(8, 'big'))
        try:
            with path.open('rb') as stream:
                while block := stream.read(1024 * 1024):
                    digest.update(block)
            after = path.lstat()
        except OSError as exc:
            raise UnsafeSource('Git dosyası okunamadı') from exc
        if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
                after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
            raise UnsafeSource('Git dosyası tarama sırasında değişti')
    if _git(root, 'rev-parse', '--verify', 'HEAD').decode('ascii').strip() != head:
        raise UnsafeSource('Git HEAD tarama sırasında değişti')
    if _git(root, 'status', '--porcelain=v1', '-z', '--untracked-files=all'):
        raise UnsafeSource('Git çalışma ağacı tarama sırasında değişti')
    return digest.hexdigest()
