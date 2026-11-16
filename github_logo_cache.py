"""Discover and locally cache project icons from authenticated GitHub repositories."""
import json
import os
import re
import subprocess
from pathlib import Path

MAX_ICON_BYTES = 2 * 1024 * 1024
EXTENSIONS = {'.ico', '.png', '.jpg', '.jpeg'}


def choose_icon(paths):
    """Prefer actual app icon assets, not documentation or screenshots."""
    candidates = []
    for value in paths:
        if not isinstance(value, str) or len(value) > 350 or '\\' in value or '..' in value.split('/'):
            continue
        p = Path(value)
        if p.suffix.lower() not in EXTENSIONS or not p.name or value.startswith('/'):
            continue
        lower = value.lower()
        if any(part in lower.split('/') for part in ('node_modules', 'screenshots', 'test', 'tests', 'docs', '.github', 'dist', 'build-output')):
            continue
        stem = p.stem.lower()
        score = 0
        if stem in ('app', 'app-icon', 'app_icon', 'icon', 'logo', 'application', 'favicon'):
            score += 70
        if 'icon' in stem or 'logo' in stem:
            score += 35
        if 'assets' in lower.split('/') or 'icons' in lower.split('/'):
            score += 20
        if p.suffix.lower() == '.ico':
            score += 15
        if any(x in stem for x in ('16', '32', '64', '128', '256')):
            score += 3
        if len(p.parts) <= 3:
            score += 5
        if score > 0:
            candidates.append((-score, len(value), lower, value))
    return sorted(candidates)[0][3] if candidates else None


def valid_image(data, suffix):
    if not isinstance(data, bytes) or not (8 <= len(data) <= MAX_ICON_BYTES):
        return False
    suffix = suffix.lower()
    if suffix == '.png':
        return data.startswith(b'\x89PNG\r\n\x1a\n')
    if suffix == '.ico':
        return data[:4] == b'\x00\x00\x01\x00'
    if suffix in ('.jpg', '.jpeg'):
        return data.startswith(b'\xff\xd8\xff')
    return False


def cache_path(slug, ext, cache_root=None):
    if not re.fullmatch(r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*', slug):
        raise ValueError('Geçersiz proje kimliği')
    if ext not in EXTENSIONS:
        raise ValueError('Desteklenmeyen logo türü')
    root = Path(cache_root) if cache_root is not None else Path.home() / '.paketleme-merkezi' / 'icons'
    return root / f'{slug}{ext}'


def github_logo(repository, slug, *, runner=subprocess.run, cache_root=None):
    """Only GitHub API endpoints for a validated owner/repo; no arbitrary URL downloads."""
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository):
        raise ValueError('Geçersiz GitHub deposu')
    no_console = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    tree = runner(['gh', 'api', f'repos/{repository}/git/trees/HEAD?recursive=1'],
                  capture_output=True, timeout=30, check=True, creationflags=no_console)
    entries = json.loads(tree.stdout.decode('utf-8'))
    if entries.get('truncated'):
        return None
    paths = [i['path'] for i in entries.get('tree', []) if i.get('type') == 'blob' and isinstance(i.get('path'), str)]
    selected = choose_icon(paths)
    if not selected:
        return None
    # GitHub API raw content through authenticated gh; no shell and no URL redirection.
    from urllib.parse import quote
    target = f'repos/{repository}/contents/{quote(selected, safe="/")}'
    response = runner(['gh', 'api', '-H', 'Accept: application/vnd.github.raw+json', target],
                      capture_output=True, timeout=30, check=True, creationflags=no_console)
    extension = Path(selected).suffix.lower()
    blob = response.stdout
    if not valid_image(blob, extension):
        return None
    path = cache_path(slug, extension, cache_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    try:
        with open(temp, 'wb') as handle:
            handle.write(blob)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    return str(path)
