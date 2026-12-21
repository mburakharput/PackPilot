"""Archive access adapter for the source-neutral card profile resolver."""
from pathlib import PurePosixPath


def preview_archive(path, *, include_icon=False):
    from archive_metadata_reader import open_metadata_archive
    from generic_exe import validate_zip_inventory
    from project_roots import zip_project_entries
    from source_manifest_readers import relevant_manifests, decode_manifest, MAX_BYTES
    from source_profile_core import resolve_card_profile

    with open_metadata_archive(path) as archive:
        validate_zip_inventory(archive)
        _, entries = zip_project_entries(archive)
        paths = frozenset(str(name) for name in entries)
        allowed = relevant_manifests(paths)
        cache = {}

        def read(name):
            if name not in paths or name not in allowed:
                raise KeyError(name)
            if name not in cache:
                item = entries[PurePosixPath(name)]
                if item.file_size > MAX_BYTES or item.flag_bits & 1:
                    raise ValueError('Arşiv metaverisi boyut/güvenlik sınırını aşıyor')
                content = archive.read(item)
                if len(content) > MAX_BYTES:
                    raise ValueError('Arşiv metaverisi büyük')
                cache[name] = decode_manifest(name, content)
            return cache[name]

        result = resolve_card_profile(paths, read)
        if include_icon and result.get('icon'):
            from expert_source_identity import ALLOWED, MAX_ICON_BYTES
            from github_logo_cache import valid_image
            icon = PurePosixPath(result['icon'])
            item = entries.get(icon)
            if item and icon.suffix.lower() in ALLOWED and item.file_size <= MAX_ICON_BYTES and not item.flag_bits & 1:
                data = archive.read(item)
                if valid_image(data, icon.suffix):
                    result['_icon_bytes'] = data
        return result
