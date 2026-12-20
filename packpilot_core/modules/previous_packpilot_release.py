"""r395: read-only discovery of a verified *published* PackPilot baseline.

Only GitHub Releases binaries and the existing schema-1 Ed25519 contract are
used. This module never reads a private source repository or authorizes install.
"""
from __future__ import annotations

import json
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Callable

from common_updater_compatibility import required_assets
from update_manifest import verify as verify_release_manifest

REPOSITORY_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*/[A-Za-z0-9_][A-Za-z0-9_.-]*\Z")
TAG_RE = re.compile(r"PackPilot-v(\d+\.\d+\.\d+(?:\.\d+)?)\Z")
MAX_RELEASES = 100


class BaselineUnavailable(ValueError):
    """Fail-closed: no authenticated, correctly signed binary baseline."""


def _version(value: str) -> tuple[int, ...]:
    from common_release_layout import VERSION
    if not isinstance(value, str) or not VERSION.fullmatch(value):
        raise BaselineUnavailable("Sürüm biçimi geçersiz")
    return tuple(int(x) for x in value.split('.'))


def _gh(*args: str) -> str:
    result = subprocess.run(
        ['gh', *args], check=True, capture_output=True, text=True,
        encoding='utf-8', timeout=120,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )
    return result.stdout


def published_candidates(release_repository: str, target_version: str, *,
                         gh: Callable[..., str] = _gh) -> list[dict]:
    """Enumerate genuine published older PackPilot tags, newest first.

    Listing metadata is untrusted; it is a *hint*, never verification evidence.
    """
    if (not isinstance(release_repository, str) or not REPOSITORY_RE.fullmatch(release_repository)
            or any(part in ('.', '..') or part.endswith('.') for part in release_repository.split('/'))):
        raise BaselineUnavailable('GitHub yayın deposu geçersiz')
    target = _version(target_version)
    try:
        rows = json.loads(gh('release', 'list', '--repo', release_repository,
                             '--limit', str(MAX_RELEASES), '--json',
                             'tagName,isDraft,isPrerelease'))
    except (ValueError, subprocess.SubprocessError, OSError) as exc:
        raise BaselineUnavailable('GitHub yayın listesi doğrulanamadı') from exc
    if not isinstance(rows, list) or len(rows) > MAX_RELEASES:
        raise BaselineUnavailable('GitHub yayın listesi biçimi geçersiz')
    candidates = {}
    for row in rows:
        if not isinstance(row, dict) or type(row.get('isDraft')) is not bool or type(row.get('isPrerelease')) is not bool:
            raise BaselineUnavailable('GitHub yayın kaydı biçimi geçersiz')
        tag = row.get('tagName')
        match = TAG_RE.fullmatch(tag) if isinstance(tag, str) else None
        if not match or row['isDraft'] or row['isPrerelease']:
            continue
        version = match.group(1)
        if _version(version) >= target:
            continue
        candidates[tag] = {'tag': tag, 'version': version,
                           'release_repository': release_repository,
                           'signed': False, 'install_authorized': False,
                           'publish_authorized': False}
    return sorted(candidates.values(), key=lambda r: _version(r['version']), reverse=True)


def verify_published_candidate(candidate: dict, trusted_public_key: str | Path, *,
                               gh: Callable[..., str] = _gh) -> dict:
    """Download only the exact three expected assets into a temporary folder.

    The trusted key is local/pinned by the caller; never downloaded from GitHub.
    """
    if not isinstance(candidate, dict):
        raise BaselineUnavailable('Yayın adayı geçersiz')
    repository, tag, version = (candidate.get(k) for k in ('release_repository', 'tag', 'version'))
    if (not isinstance(repository, str) or not REPOSITORY_RE.fullmatch(repository)
            or any(part in ('.', '..') or part.endswith('.') for part in repository.split('/'))):
        raise BaselineUnavailable('Yayın deposu geçersiz')
    if not isinstance(tag, str) or not isinstance(version, str) or tag != 'PackPilot-v' + version:
        raise BaselineUnavailable('Yayın etiketi geçersiz')
    _version(version)
    expected = required_assets('packpilot', version)
    # Re-read the published release status: a stale listing cannot be trusted.
    try:
        detail = json.loads(gh('release', 'view', tag, '--repo', repository, '--json',
                               'tagName,isDraft,isPrerelease,assets'))
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise BaselineUnavailable('Yayın ayrıntısı alınamadı') from exc
    if (not isinstance(detail, dict) or detail.get('tagName') != tag
            or detail.get('isDraft') is not False or detail.get('isPrerelease') is not False):
        raise BaselineUnavailable('Yayın artık yayımlanmış ve uygun durumda değil')
    assets = detail.get('assets')
    if not isinstance(assets, list) or not all(isinstance(a, dict) and isinstance(a.get('name'), str) for a in assets):
        raise BaselineUnavailable('Yayın dosya listesi geçersiz')
    names = [a['name'] for a in assets]
    if len(names) != len(set(names)) or not set(expected).issubset(set(names)):
        raise BaselineUnavailable('Yayın dosyaları eksik veya çakışıyor')
    with tempfile.TemporaryDirectory(prefix='packpilot-baseline-r395-') as d:
        directory = Path(d)
        try:
            for name in expected:
                gh('release', 'download', tag, '--repo', repository,
                   '--pattern', name, '--dir', str(directory))
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            raise BaselineUnavailable('Yayın dosyaları indirilemedi') from exc
        artifact, manifest, signature = (directory / name for name in expected)
        if any(not p.is_file() or p.is_symlink() for p in (artifact, manifest, signature)):
            raise BaselineUnavailable('Doğrulama dosyaları eksik veya bağlantı')
        if set(p.name for p in directory.iterdir()) != set(expected):
            raise BaselineUnavailable('Beklenmeyen yayın dosyası indirildi')
        try:
            signed = verify_release_manifest(artifact, manifest, signature, trusted_public_key,
                                             'packpilot', version)
        except (Exception,) as exc:
            raise BaselineUnavailable('Ed25519 imzası veya Setup SHA-256 doğrulanamadı') from exc
    return {'schema': 'packpilot-published-baseline-v1', 'release_repository': repository,
            'tag': tag, 'version': version, 'setup_name': signed['name'],
            'setup_sha256': signed['sha256'], 'setup_size': signed['size'],
            'signature_verified': True, 'install_authorized': False,
            'publish_authorized': False, 'file_inventory_available': False}


def discover_previous_release(release_repository: str, target_version: str,
                              trusted_public_key: str | Path, *, gh: Callable[..., str] = _gh) -> dict:
    """Use latest published older release; NEVER silently downgrade to another one.

    If the latest older published candidate fails signature verification, stop.
    This prevents choosing an older but valid baseline without explicit intent.
    """
    matches = published_candidates(release_repository, target_version, gh=gh)
    if not matches:
        raise BaselineUnavailable('Doğrulanabilecek önceki PackPilot yayını bulunamadı; Tam Setup gerekli')
    return verify_published_candidate(matches[0], trusted_public_key, gh=gh)
