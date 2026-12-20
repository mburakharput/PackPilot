"""Untrusted icon choices for a selected source, read only on an inspection worker.

No source archive extraction, execution or release-setting mutation occurs here.
"""
from pathlib import Path, PurePosixPath

MAX_BYTES = 512 * 1024


def available_icons(snapshot):
    """Return unique, unambiguous scoped inventory paths for UI choices."""
    if not isinstance(snapshot, dict):
        return []
    from project_icon_discovery import FORMATS
    result = []
    for raw in snapshot.get('icon_candidates', []):
        if not isinstance(raw, str) or not raw or len(raw) > 320 or "\\" in raw:
            continue
        path = PurePosixPath(raw)
        if (path.is_absolute() or '..' in path.parts or '.' in path.parts
                or ':' in raw or path.suffix.lower() not in FORMATS):
            continue
        if raw not in result:
            result.append(raw)
    return result[:40]


def reconcile_icon_choice(snapshot, choice):
    """Never accept a choice not in THIS inspection's scoped inventory."""
    return choice if isinstance(choice, str) and choice in available_icons(snapshot) else None


def _local_icon(source, icon):
    from local_source_prepare import _path_has_link_component
    from github_logo_cache import valid_image
    root = Path(source).expanduser()
    path = root.joinpath(*PurePosixPath(icon).parts)
    if _path_has_link_component(root) or _path_has_link_component(path):
        return None
    try:
        from path_safety import resolve_existing
        resolved_root = resolve_existing(root)
        resolved_path = resolve_existing(path)
        resolved_path.relative_to(resolved_root)
        if not resolved_path.is_file() or resolved_path.stat().st_size > MAX_BYTES:
            return None
        data = resolved_path.read_bytes()
        return data if len(data) <= MAX_BYTES and valid_image(data, path.suffix) else None
    except (OSError, ValueError):
        return None


def _archive_icon(source, icon):
    from archive_metadata_reader import open_metadata_archive
    from github_logo_cache import valid_image
    try:
        with open_metadata_archive(Path(source)) as archive:
            hits = [entry for entry in archive.infolist()
                    if entry.filename.replace('\\', '/') == icon]
            if len(hits) != 1:
                return None
            entry = hits[0]
            if entry.flag_bits & 1 or not 0 < entry.file_size <= MAX_BYTES:
                return None
            data = archive.read(entry)
            return data if len(data) <= MAX_BYTES and valid_image(data, Path(icon).suffix) else None
    except (OSError, ValueError, RuntimeError, KeyError, UnicodeError):
        return None


def _github_icon(repository, commit, icon):
    """Fetch only an inventory-listed asset at the inspected immutable commit."""
    import base64
    import re
    from urllib.parse import quote
    from github_logo_cache import valid_image
    if not re.fullmatch(r'[a-f0-9]{40}', str(commit or '')):
        return None
    try:
        from github_repository_preview import _api
        payload = _api(f'repos/{repository}/contents/{quote(icon, safe="/")}?ref={commit}')
        if not isinstance(payload, dict) or payload.get('type') != 'file' or payload.get('encoding') != 'base64':
            return None
        size = payload.get('size')
        content = payload.get('content')
        if not isinstance(size, int) or not 0 < size <= MAX_BYTES or not isinstance(content, str) or len(content) > 750000:
            return None
        data = base64.b64decode("".join(content.split()), validate=True)
        return data if len(data) == size and valid_image(data, Path(icon).suffix) else None
    except (OSError, ValueError, TypeError, KeyError, UnicodeError):
        return None


def apply_icon_choice(result, *, source, mode, choice):
    """Read/validate chosen artwork off the UI thread, without trusting UI paths.

    Returns the original identity metadata unchanged when artwork is missing.
    """
    if not isinstance(result, dict) or not choice:
        return result
    snapshot = result.get('_source_intelligence')
    icon = reconcile_icon_choice(snapshot, choice)
    if not icon:
        return result
    if mode == 'github':
        from release_center_profiles import validate_repository
        try:
            repository = validate_repository(source)
            data = _github_icon(repository, result.get('_commit'), icon)
        except (TypeError, ValueError):
            data = None
    else:
        from archive_source import is_source_archive
        path = Path(source).expanduser()
        data = _local_icon(path, icon) if path.is_dir() else _archive_icon(path, icon) if is_source_archive(path) else None
    if data is None:
        result['icon'] = ''
        result.pop('_icon_bytes', None)
        result['_recipe_warning'] = 'Seçilen simge doğrulanamadı; farklı bir simge seçin.'
        return result
    result['icon'] = icon
    result['_icon_bytes'] = data
    result['_explicit_icon_choice'] = True
    # The user resolved a candidate conflict. This still does NOT certify a
    # built Windows icon, successful compilation or signed release.
    updated = dict(snapshot)
    updated['icon_candidate'] = icon
    updated['icon_ambiguous'] = False
    updated['icon_selected_by_user'] = True
    updated['icon_verified'] = False
    result['_source_intelligence'] = updated
    return result
