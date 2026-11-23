"""Bounded read-only PWA declarations. Never fetch assets or execute service workers."""
import json
from pathlib import PurePosixPath


def inspect_pwa(files, read, add):
    for path in sorted(files):
        if PurePosixPath(path).name.casefold() not in {'manifest.webmanifest', 'site.webmanifest', 'manifest.json'}:
            continue
        raw = read(path)
        try:
            manifest = json.loads(raw) if isinstance(raw, str) else raw
        except (ValueError, TypeError):
            continue
        if not isinstance(manifest, dict):
            continue
        if (PurePosixPath(path).name == 'manifest.json' and
                (manifest.get('manifest_version') is not None or not isinstance(manifest.get('start_url'), str))):
            continue
        for field in ('name', 'short_name', 'id', 'start_url', 'display', 'scope'):
            value = manifest.get(field)
            if isinstance(value, str) and 0 < len(value) <= 256 and all(c.isprintable() for c in value):
                group = 'identity' if field in ('name', 'short_name', 'id') else 'architecture'
                add(group, 'pwa_' + field, value, path, 'pwa.manifest.' + field, 'declared')
        for icon in manifest.get('icons', [])[:30] if isinstance(manifest.get('icons'), list) else []:
            if not isinstance(icon, dict):
                continue
            src = icon.get('src')
            if not isinstance(src, str) or not 0 < len(src) <= 320:
                continue
            if (src.startswith(('/', '.', 'http:', 'https:', 'data:')) or ':' in src
                    or '\\' in src or '..' in PurePosixPath(src).parts):
                continue
            add('visuals', 'pwa_icon', src, path, 'pwa.manifest.icons', 'declared')
