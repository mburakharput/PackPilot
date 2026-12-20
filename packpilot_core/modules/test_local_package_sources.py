"""Explicit, hash-verified local source archives for test-only wheel builds.

This is *not* a trust assertion: manifests inside an untrusted project can also
be modified. Building Python source executes project code; it is only attempted
for a clearly declared, hash-matching archive in the already isolated test flow.
Never use generated wheels for publishing or modify source manifests.
"""
import hashlib
import json
import re
from pathlib import Path, PurePosixPath
import tarfile
import zipfile

from packaging.utils import canonicalize_name
from packaging.version import Version

MANIFEST = 'packpilot-test-wheels.json'
_MAX_MANIFEST = 64 * 1024
_MAX_ARCHIVE = 100 * 1024 * 1024
_ALLOWED_FOLDERS = ('vendor', 'wheels', 'wheelhouse', 'packages', 'third_party', 'dist')


def _safe_archive(path):
    """Refuse traversal, links and decompression bombs before invoking pip wheel."""
    total, count = 0, 0
    try:
        if path.name.endswith(('.tar.gz', '.tgz')):
            with tarfile.open(path, 'r:gz') as archive:
                for member in archive:
                    count += 1
                    total += member.size
                    if (count > 20000 or total > 400 * 1024 * 1024 or member.issym() or member.islnk()
                            or not (member.isfile() or member.isdir())):
                        raise ValueError('Kaynak arşivi güvensiz üye içeriyor')
                    _check_member_path(member.name)
        elif path.suffix == '.zip':
            with zipfile.ZipFile(path) as archive:
                for member in archive.infolist():
                    count += 1
                    total += member.file_size
                    unix_mode = (member.external_attr >> 16) & 0o170000
                    if count > 20000 or total > 400 * 1024 * 1024 or unix_mode == 0o120000:
                        raise ValueError('Kaynak arşivi güvensiz üye içeriyor')
                    _check_member_path(member.filename)
        else:
            raise ValueError('Desteklenmeyen yerel kaynak paketi')
    except (tarfile.TarError, zipfile.BadZipFile, OSError) as error:
        raise ValueError('Yerel kaynak arşivi doğrulanamadı') from error


def _check_member_path(value):
    path = PurePosixPath(value)
    if not value or '\\' in value or path.is_absolute() or '..' in path.parts or ':' in value:
        raise ValueError('Kaynak arşivinde güvenli olmayan dosya yolu')


def verified_sources(root):
    """Read only explicit manifest, verify a bounded local archive and its digest."""
    root = Path(root).resolve()
    manifest = root / MANIFEST
    if not manifest.exists():
        return []
    if (manifest.is_symlink() or manifest.is_junction() or not manifest.is_file()
            or manifest.stat().st_size > _MAX_MANIFEST):
        raise ValueError('Yerel paket kaynak manifesti güvenli değil')
    try:
        data = json.loads(manifest.read_text(encoding='utf-8'))
    except (ValueError, UnicodeError) as error:
        raise ValueError('Yerel paket kaynak manifesti geçersiz') from error
    if not isinstance(data, dict) or data.get('schema') != 1 or not isinstance(data.get('packages'), list) or len(data['packages']) > 32:
        raise ValueError('Yerel paket kaynak manifesti şeması geçersiz')
    found = []
    for item in data['packages']:
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) for k in ('name', 'version', 'source', 'sha256')):
            raise ValueError('Yerel paket kaydı geçersiz')
        try:
            name, version = canonicalize_name(item['name'], validate=True), Version(item['version'])
        except ValueError as error:
            raise ValueError('Yerel paket kimliği veya sürümü geçersiz') from error
        path = PurePosixPath(item['source'])
        if (path.is_absolute() or len(path.parts) < 2 or path.parts[0] not in _ALLOWED_FOLDERS
                or '..' in path.parts or '\\' in item['source'] or ':' in item['source']
                or not path.name.endswith(('.tar.gz', '.tgz', '.zip'))):
            raise ValueError('Yerel paket kaynak yolu güvenli değil')
        archive = root.joinpath(*path.parts)
        if (not archive.is_file() or archive.is_symlink() or archive.is_junction()
                or archive.stat().st_size > _MAX_ARCHIVE or not archive.resolve().is_relative_to(root)):
            raise ValueError('Yerel paket kaynak arşivi bulunamadı veya güvenli değil: ' + item['source'])
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        if not re.fullmatch('[a-fA-F0-9]{64}', item['sha256']) or digest != item['sha256'].lower():
            raise ValueError('Yerel paket kaynak SHA-256 uyuşmuyor: ' + item['source'])
        _safe_archive(archive)
        found.append({'name': name, 'version': str(version), 'path': archive, 'sha256': digest})
    return found


def matching_verified_source(records, name, version):
    candidates = [row for row in records if row['name'] == canonicalize_name(name)
                  and Version(row['version']) == Version(version)]
    if len(candidates) > 1:
        raise ValueError('Bir paket sürümü için birden fazla doğrulanmış kaynak var')
    return candidates[0] if candidates else None
