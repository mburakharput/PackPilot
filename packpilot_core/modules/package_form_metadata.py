"""Local file access adapter for the common application-card profile."""
from pathlib import Path


def preview_fields(raw):
    if not isinstance(raw, str) or not raw:
        return {}
    source = Path(raw).expanduser()
    if not source.exists():
        # A repository string is a source locator, not an alternate identity reader.
        from generic_exe import repository
        try:
            repo = repository(raw)
            return {'publisher': repo.split('/')[0], 'url': 'https://github.com/' + repo}
        except (ValueError, TypeError):
            return {}
    try:
        from local_source_prepare import _path_has_link_component, project_root_for_entry
        from archive_source import is_source_archive
        from project_roots import resolve_project_root
        if _path_has_link_component(source):
            return {}
        if source.is_file() and is_source_archive(source):
            from archive_metadata import preview_archive
            return preview_archive(source)
        if source.is_file():
            source = project_root_for_entry(source)
        root = resolve_project_root(source)
        if _path_has_link_component(root):
            return {}
        from source_intelligence import _bounded_local_inventory
        from source_manifest_readers import local_profile
        files = set(_bounded_local_inventory(root))
        result = local_profile(root, files)
        if result.get('license_file'):
            result['license_file'] = str(root / result['license_file'])
        icon = result.get('icon')
        if icon:
            candidate = root / icon
            if candidate.is_file() and not _path_has_link_component(candidate):
                result['icon'] = str(candidate)
        return result
    except (OSError, ValueError, TypeError, KeyError, UnicodeError):
        return {}
