"""Read-only version suggestion for a selected local source.

Hints never replace the signed identity checks performed by the build pipeline.
"""
from pathlib import Path
import re

_VERSION = re.compile(r'^[0-9]+(?:\.[0-9]+){1,3}(?:[-+][0-9A-Za-z.-]+)?$')


def preview_version(selected):
    """Return a bounded, declaratively detected version or an empty string.

    ZIP inspection uses the existing safe inventory checker, without extraction.
    The caller must run this off the Qt GUI thread for large projects.
    """
    path = Path(selected).expanduser()
    from local_source_prepare import _path_has_link_component
    if not path.exists() or _path_has_link_component(path):
        return ''
    from package_form_metadata import preview_fields
    if path.is_file() and path.suffix.lower() == '.zip':
        from archive_metadata import preview_archive
        data = preview_archive(path)
    else:
        data = preview_fields(str(path))
    version = data.get('version', '')
    return version.strip() if isinstance(version, str) and _VERSION.fullmatch(version.strip()) else ''
