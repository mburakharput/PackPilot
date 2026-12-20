"""Read bounded, declarative WebExtension manifests without executing code."""
import json
from pathlib import PurePosixPath


def _safe_icon(value):
    if not isinstance(value, str) or not 0 < len(value) <= 320:
        return False
    p = PurePosixPath(value)
    return (not p.is_absolute() and not value.startswith('.') and
            not any(part in ('..', '') for part in p.parts) and
            not any(char in value for char in ('\\', ':', '?', '#', '\x00')) and
            all(ord(c) >= 32 for c in value))


def inspect_extensions(files, read, add):
    """Only inspect manifests in unmistakable extension roots or named variants."""
    for path in sorted(files):
        low = path.casefold()
        if low not in ('extension/manifest.json', 'browser-extension/manifest.json') and not (
            PurePosixPath(path).name.casefold() in ('manifest.chrome.json', 'manifest.firefox.json')
        ):
            continue
        raw = read(path)
        try:
            doc = json.loads(raw) if isinstance(raw, str) else raw
        except (ValueError, TypeError):
            continue
        if not isinstance(doc, dict) or doc.get('manifest_version') not in (2, 3):
            continue
        add('architecture', 'extension_manifest_version', str(doc['manifest_version']), path,
            'extension.manifest.version', 'declared')
        for field in ('name', 'short_name', 'version', 'description'):
            value = doc.get(field)
            if isinstance(value, str) and 0 < len(value) <= 256 and value.isprintable():
                add('architecture',
                    'extension_' + field, value, path, 'extension.manifest.' + field, 'declared')
        icons = doc.get('icons')
        if isinstance(icons, dict):
            for size, value in list(sorted(icons.items(), key=lambda item: str(item[0])))[:30]:
                if str(size) in {'16', '32', '48', '64', '96', '128', '256', '512'} and _safe_icon(value):
                    add('visuals', 'extension_icon', value, path,
                        'extension.manifest.icons', 'declared')
        for kind in ('action', 'browser_action', 'page_action'):
            settings = doc.get(kind)
            if not isinstance(settings, dict):
                continue
            icon = settings.get('default_icon')
            values = list(icon.values())[:20] if isinstance(icon, dict) else [icon]
            for value in values:
                if _safe_icon(value):
                    add('visuals', 'extension_action_icon', value, path,
                        'extension.manifest.action_icon', 'declared')
        permissions = doc.get('permissions')
        if isinstance(permissions, list):
            for perm in permissions[:30]:
                if isinstance(perm, str) and 0 < len(perm) <= 100 and perm.isprintable():
                    add('security', 'declared_permission', perm, path,
                        'extension.manifest.permissions', 'declared')
