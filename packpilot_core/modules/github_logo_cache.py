"""Discover and locally cache project icons from authenticated GitHub repositories."""
import json
import os
import re
import subprocess
from tempfile import NamedTemporaryFile
from pathlib import Path

MAX_ICON_BYTES = 2 * 1024 * 1024
EXTENSIONS = {'.ico', '.png', '.jpg', '.jpeg', '.webp', '.svg'}


def choose_icon(paths, *, preferred=None):
    """Prefer actual app icon assets, not documentation or screenshots."""
    candidates = _ranked_icons(paths, preferred=preferred)
    return candidates[0] if candidates else None


def _ranked_icons(paths, *, preferred=None):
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
        parts = lower.split('/')
        # Declared desktop/build icons win over web favicons and incidental logos.
        score = 200 if preferred and value == preferred else 0
        if stem in ('favicon', 'apple-touch-icon', 'site-icon', 'site_icon'):
            score -= 120
        if p.suffix.lower() == '.ico' and ('build' in parts or 'installer' in parts or 'desktop' in parts):
            score += 90
        if p.suffix.lower() == '.ico' and stem not in ('favicon',):
            score += 40
        if 'public' in parts or 'web' in parts or 'website' in parts:
            score -= 40
        if stem in ('app', 'app-icon', 'app_icon', 'icon', 'logo', 'application', 'favicon'):
            score += 70
        if 'icon' in stem or 'logo' in stem:
            score += 35
        # Project-named native icons (e.g. build/rundows.ico) are legitimate.
        if p.suffix.lower() == '.ico' and stem not in ('favicon',) and len(stem) > 2:
            score += 15
        if 'assets' in lower.split('/') or 'icons' in lower.split('/'):
            score += 20
        if p.suffix.lower() == '.ico':
            score += 15
        if any(x in stem for x in ('512', '256', '128@2x', '128x128@2x')):
            score += 30
        elif '128' in stem:
            score += 20
        elif '64' in stem:
            score += 8
        elif any(x in stem for x in ('16x16', '32x32', '16', '32')):
            score -= 25
        if len(p.parts) <= 3:
            score += 5
        if score > 0:
            candidates.append((-score, len(value), lower, value))
    return [item[3] for item in sorted(candidates)]


def valid_image(data, suffix):
    if not isinstance(data, bytes) or not (8 <= len(data) <= MAX_ICON_BYTES):
        return False
    suffix = suffix.lower()
    if suffix == '.svg':
        try:
            from windows_icon import validate_svg_artwork
            validate_svg_artwork(data.decode('utf-8-sig'))
            return True
        except (UnicodeError, ValueError, RecursionError):
            return False
    if suffix == '.png':
        return data.startswith(b'\x89PNG\r\n\x1a\n')
    if suffix == '.ico':
        return data[:4] == b'\x00\x00\x01\x00'
    if suffix in ('.jpg', '.jpeg'):
        return data.startswith(b'\xff\xd8\xff')
    if suffix == '.webp':
        return data[:4] == b'RIFF' and data[8:12] == b'WEBP'
    return False


def cache_path(slug, ext, cache_root=None):
    if not re.fullmatch(r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*', slug):
        raise ValueError('Geçersiz proje kimliği')
    if ext not in EXTENSIONS:
        raise ValueError('Desteklenmeyen logo türü')
    root = Path(cache_root) if cache_root is not None else Path.home() / '.paketleme-merkezi' / 'icons'
    return root / f'{slug}{ext}'

def store_logo(slug, filename, data, *, cache_root=None):
    extension = Path(filename).suffix.lower()
    if not valid_image(data, extension):
        return None
    path = cache_path(slug, extension, cache_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile(dir=path.parent, suffix='.tmp', delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(data)
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return str(path)


def github_logo(repository, slug, *, runner=subprocess.run, cache_root=None, preferred=None):
    """Only GitHub API endpoints for a validated owner/repo; no arbitrary URL downloads."""
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository):
        raise ValueError('Geçersiz GitHub deposu')
    no_console = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    # HEAD is not guaranteed to resolve in the GitHub Trees API. Resolve
    # the repository's actual default branch when the shortcut is rejected.
    try:
        tree = runner(['gh', 'api', f'repos/{repository}/git/trees/HEAD?recursive=1'],
                      capture_output=True, timeout=30, check=True, creationflags=no_console)
        entries = json.loads(tree.stdout.decode('utf-8'))
    except (subprocess.CalledProcessError, ValueError, UnicodeError, KeyError):
        info = runner(['gh', 'api', f'repos/{repository}'],
                      capture_output=True, timeout=30, check=True, creationflags=no_console)
        metadata = json.loads(info.stdout.decode('utf-8'))
        branch = metadata.get('default_branch') if isinstance(metadata, dict) else None
        if not isinstance(branch, str) or not re.fullmatch(r'[A-Za-z0-9_./-]{1,180}', branch) or '..' in branch:
            raise ValueError('GitHub varsayılan dalı doğrulanamadı')
        from urllib.parse import quote
        tree = runner(['gh', 'api', f'repos/{repository}/git/trees/{quote(branch, safe="")}?recursive=1'],
                      capture_output=True, timeout=30, check=True, creationflags=no_console)
        entries = json.loads(tree.stdout.decode('utf-8'))
    if entries.get('truncated'):
        return None
    paths = [i['path'] for i in entries.get('tree', []) if i.get('type') == 'blob' and isinstance(i.get('path'), str)]
    # The top-ranked icon can be malformed or absent in the target branch.
    # Try a bounded set of real app assets, never documentation or SVG scripts.
    from urllib.parse import quote
    blob = None
    extension = None
    for selected in _ranked_icons(paths, preferred=preferred)[:8]:
        target = f'repos/{repository}/contents/{quote(selected, safe="/")}'
        candidate_extension = Path(selected).suffix.lower()
        try:
            response = runner(['gh', 'api', '-H', 'Accept: application/vnd.github.raw+json', target],
                              capture_output=True, timeout=30, check=True, creationflags=no_console)
            image = response.stdout
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
            image = b''
        if not valid_image(image, candidate_extension):
            # Some GitHub/gh versions return JSON for the raw media type.
            # Retry as a bounded, validated base64 Contents API response.
            try:
                encoded = runner(['gh', 'api', target], capture_output=True, timeout=30,
                                 check=True, creationflags=no_console)
                import base64
                details = json.loads(encoded.stdout.decode('utf-8'))
                if (isinstance(details, dict) and details.get('type') == 'file'
                        and details.get('encoding') == 'base64'
                        and type(details.get('size')) is int
                        and 0 < details['size'] <= MAX_ICON_BYTES
                        and isinstance(details.get('content'), str)
                        and len(details['content']) <= 3 * MAX_ICON_BYTES):
                    image = base64.b64decode(details['content'], validate=False)
                    if len(image) != details['size']:
                        image = b''
            except (OSError, ValueError, TypeError, UnicodeError, subprocess.SubprocessError):
                continue
        if valid_image(image, candidate_extension):
            blob, extension = image, candidate_extension
            break
    if blob is None:
        return None
    return store_logo(slug, 'icon' + extension, blob, cache_root=cache_root)
