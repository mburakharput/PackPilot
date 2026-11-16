"""Read-only, declarative entry/build hints shared by local and GitHub previews.

These are display suggestions only: a recognized script name does not grant
permission to run it and does not establish test or build readiness.
"""
from pathlib import PurePosixPath


def _safe_path(value):
    if not isinstance(value, str) or not value or len(value) > 256:
        return ''
    if '\\' in value or ':' in value or '\x00' in value:
        return ''
    path = PurePosixPath(value)
    if path.is_absolute() or '..' in path.parts or value.startswith('./../'):
        return ''
    return path.as_posix().removeprefix('./')


def declared_hints(package, paths, *, desktop=None):
    """Suggest existing declared entry and npm script; never evaluate scripts."""
    if not isinstance(package, dict):
        return {}
    files = set(paths)
    result = {}
    entry = _safe_path((desktop or {}).get('entry')) if isinstance(desktop, dict) else ''
    if not entry:
        entry = _safe_path(package.get('main'))
    if entry and entry in files:
        result['entry'] = entry
    scripts = package.get('scripts')
    if isinstance(scripts, dict):
        # Only report a script that is actually declared. Its contents are
        # never executed, read, or transferred to a shell by this inspector.
        for name in ('dist', 'package', 'build'):
            if isinstance(scripts.get(name), str) and scripts[name].strip():
                result['recipe'] = 'npm run ' + name
                break
    return result
