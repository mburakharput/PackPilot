"""Fail-closed verification/staging for future differential updates.

This module intentionally does NOT alter installed files. Deploying verified deltas
requires a trusted, out-of-process, transactional Windows installer and rollback.
"""
import hashlib
import io
import json
import re
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from secure_update import load_policy, no_links, version_tuple

MAX_DELTA_BYTES = 128 * 1024 * 1024
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_FILE_COUNT = 1024
MAX_MANIFEST_BYTES = 256 * 1024
_SHA = re.compile(r'[0-9a-f]{64}\Z')
_SAFE_SEGMENT = re.compile(r'[A-Za-z0-9_][A-Za-z0-9._ -]*\Z')
_RESERVED = {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)), *(f'LPT{i}' for i in range(1, 10))}


def safe_relative_path(value):
    if not isinstance(value, str) or not value or '\\' in value or '\x00' in value or ':' in value:
        raise ValueError('Güncelleme dosya yolu geçersiz')
    path = PurePosixPath(value)
    if (path.is_absolute() or len(path.parts) < 1 or
            any(p in ('.', '..') or not _SAFE_SEGMENT.fullmatch(p) or p.endswith(('.', ' ')) or p.split('.')[0].upper() in _RESERVED for p in value.split('/'))):
        raise ValueError('Güncelleme yolu kurulum dışına çıkamaz')
    return value


def verify_delta_manifest(raw, signature, policy_path, current_version):
    """Verify signed manifest and return a closed-schema plan, without installing."""
    policy, key = load_policy(policy_path)
    if not isinstance(raw, bytes) or len(raw) > MAX_MANIFEST_BYTES or not isinstance(signature, bytes) or len(signature) != 64:
        raise ValueError('Delta manifest boyutu veya imzası geçersiz')
    try:
        key.verify(signature, raw)
    except Exception as exc:
        raise ValueError('Delta manifest Ed25519 imzası geçersiz') from exc
    try:
        doc = json.loads(raw)
    except (ValueError, UnicodeError) as exc:
        raise ValueError('Delta manifest okunamadı') from exc
    expected = {'schema', 'kind', 'app', 'base_version', 'version', 'tag', 'archive_name', 'archive_size', 'archive_sha256', 'files'}
    if not isinstance(doc, dict) or set(doc) != expected or type(doc['schema']) is not int or doc['schema'] != 1 or doc['kind'] != 'delta':
        raise ValueError('Delta manifest şeması geçersiz')
    if doc['app'] != policy['app'] or doc['base_version'] != current_version:
        raise ValueError('Delta uygulama veya başlangıç sürümü uyuşmuyor')
    if version_tuple(doc['version']) <= version_tuple(current_version, installed=True):
        raise ValueError('Delta sürümü daha yeni olmalı')
    if doc['tag'] != policy['app'] + '-v' + doc['version']:
        raise ValueError('Delta GitHub yayın etiketi uyuşmuyor')
    if not isinstance(doc['archive_name'], str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*\.zip', doc['archive_name']) or '..' in doc['archive_name']:
        raise ValueError('Delta arşiv adı geçersiz')
    if type(doc['archive_size']) is not int or not (0 < doc['archive_size'] <= MAX_DELTA_BYTES) or not isinstance(doc['archive_sha256'], str) or not _SHA.fullmatch(doc['archive_sha256']):
        raise ValueError('Delta arşiv özeti veya boyutu geçersiz')
    files = doc['files']
    if not isinstance(files, list) or not (1 <= len(files) <= MAX_FILE_COUNT):
        raise ValueError('Delta dosya listesi geçersiz')
    visited = set()
    for entry in files:
        if not isinstance(entry, dict) or set(entry) != {'path', 'old_sha256', 'new_sha256', 'size'}:
            raise ValueError('Delta dosya kaydı geçersiz')
        name = safe_relative_path(entry['path'])
        folded = name.casefold()
        if folded in visited:
            raise ValueError('Delta dosya yolları çakışıyor')
        visited.add(folded)
        for field in ('old_sha256', 'new_sha256'):
            if not isinstance(entry[field], str) or not _SHA.fullmatch(entry[field]):
                raise ValueError('Delta dosya özeti geçersiz')
        if type(entry['size']) is not int or not (0 <= entry['size'] <= MAX_FILE_BYTES):
            raise ValueError('Delta dosya boyutu geçersiz')
    return doc


def stage_verified_delta(raw_archive, manifest, staging_parent):
    """Extract strictly enumerated, hash-checked regular files to a fresh staging dir.

    Returns directory only after all files validate. No installed files are touched.
    """
    if not isinstance(raw_archive, bytes) or len(raw_archive) != manifest['archive_size'] or hashlib.sha256(raw_archive).hexdigest() != manifest['archive_sha256']:
        raise ValueError('Delta arşiv boyutu veya SHA-256 değeri uyuşmuyor')
    parent = no_links(staging_parent)
    parent.mkdir(parents=True, exist_ok=True)
    target = Path(tempfile.mkdtemp(prefix='packpilot-delta-', dir=parent))
    try:
        with zipfile.ZipFile(io.BytesIO(raw_archive)) as archive:
            members = archive.infolist()
            names = {e['path'] for e in manifest['files']}
            if len(members) != len(names) or {m.filename for m in members} != names:
                raise ValueError('Delta arşivinde beklenmeyen veya yinelenmiş dosya var')
            expected = {e['path']: e for e in manifest['files']}
            for member in members:
                name = safe_relative_path(member.filename)
                entry = expected[name]
                mode = (member.external_attr >> 16) & 0o170000
                if member.is_dir() or mode not in (0, 0o100000) or member.file_size != entry['size']:
                    raise ValueError('Delta arşiv dosya tipi veya boyutu geçersiz')
                if member.file_size > MAX_FILE_BYTES:
                    raise ValueError('Delta dosya boyutu sınırı aşıldı')
                content = archive.read(member)
                if len(content) != entry['size'] or hashlib.sha256(content).hexdigest() != entry['new_sha256']:
                    raise ValueError('Delta dosya SHA-256 doğrulaması başarısız')
                dest = target.joinpath(*PurePosixPath(name).parts)
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open('xb') as stream:
                    stream.write(content)
        return target
    except Exception:
        import shutil
        shutil.rmtree(target, ignore_errors=True)
        raise


def check_installed_base(manifest, installed_root):
    """Reject mismatched installed files before any patch could be applied. Read-only."""
    root = no_links(installed_root)
    if not root.is_dir():
        raise ValueError('Kurulu uygulama klasörü bulunamadı')
    for entry in manifest['files']:
        source = no_links(root.joinpath(*PurePosixPath(safe_relative_path(entry['path'])).parts))
        if not source.is_file() or source.stat().st_size > MAX_FILE_BYTES:
            raise ValueError('Kurulu dosya bulunamadı veya boyutu geçersiz')
        with source.open('rb') as stream:
            actual = hashlib.file_digest(stream, 'sha256').hexdigest()
        if actual != entry['old_sha256']:
            raise ValueError('Kurulu dosya değişmiş; hızlı güncelleme engellendi')
    return True
