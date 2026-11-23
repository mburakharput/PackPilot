"""Shared selected-component adapter; hints never authorize source execution."""
from pathlib import Path
from archive_source import is_source_archive
from archive_metadata_reader import open_metadata_archive

from source_components import component_directory, validate_component


def inspect_selected_profile(source, *, mode, include_icon, component):
    from expert_project_profile import FIELD_NAMES, inspect_profile
    validate_component(component)
    if mode == 'github':
        from github_repository_preview import preview_repository
        preview = preview_repository(source, component=component, include_icon=include_icon)
        result = {field: preview.get(field, '') for field in FIELD_NAMES}
        for key in ('_discovered_build_plan', '_discovered_test_plan', '_version_editable', '_recipe_warning'):
            if key in preview:
                result[key] = preview[key]
        result.update(_source_intelligence=preview['_source_intelligence'],
                      _source_components=preview.get('_source_components', []),
                      _commit=preview['commit_sha'], _selected_component=component,
                      _icon_bytes=preview.get('_icon_bytes'))
        prefix = '' if component == '.' else component + '/'
        if prefix and result.get('icon', '').startswith(prefix):
            result['icon'] = result['icon'][len(prefix):]
        return result
    path = Path(source).expanduser()
    if path.is_dir():
        from source_intelligence import inspect_local_component_identity
        root = path
        selected = component_directory(root, component)
        result = inspect_profile(selected, include_icon=include_icon)
        snapshot = inspect_local_component_identity(root, component)
    elif path.is_file() and is_source_archive(path):
        from source_intelligence import inspect_zip_component_identity
        snapshot = inspect_zip_component_identity(path, component)
        hints = snapshot.get('component_profile') or {}
        result = {field: hints.get(field, '') for field in FIELD_NAMES}
        result.update({key: value for key, value in hints.items() if key.startswith('_')})
        result['technology'] = snapshot.get('technology', '') or hints.get('technology', '')
        icon = snapshot.get('icon_candidate')
        result['icon'] = icon or ''
        if include_icon and icon:
            # Optional artwork must never invalidate otherwise sound product
            # identity. Reject duplicate archive members rather than letting
            # an archive reader silently choose the first matching payload.
            try:
                with open_metadata_archive(path) as archive:
                    entries = [item for item in archive.infolist()
                               if item.filename.replace('\\', '/') == icon]
                    if len(entries) != 1:
                        result['icon'] = ''
                        result['_recipe_warning'] = (
                            'Uygulama simgesi arşivde bulunamadı veya aynı yolla tekrar ediyor.')
                    else:
                        entry = entries[0]
                        if not entry.flag_bits & 1 and entry.file_size <= 512 * 1024:
                            from github_logo_cache import valid_image
                            data = archive.read(entry)
                            if len(data) <= 512 * 1024 and valid_image(data, Path(icon).suffix):
                                result['_icon_bytes'] = data
            except (OSError, ValueError, RuntimeError, KeyError, UnicodeError):
                result.pop('_icon_bytes', None)
                result['_recipe_warning'] = 'Kaynak simgesi güvenli biçimde okunamadı.'
    else:
        raise ValueError('Bu kaynak için güvenli bileşen önizlemesi kullanılamıyor.')
    result.update(snapshot.get('identity', {}))
    if snapshot.get('icon_ambiguous'):
        result['icon'] = ''
        result.pop('_icon_bytes', None)
        result['_recipe_warning'] = 'Birden fazla logo bulundu; Proje Yapılandırması bölümünde uygulama simgesini seçin.'
    result['_source_intelligence'] = snapshot
    result['_selected_component'] = component
    # Packaging runs with the selected subtree as its source root.
    icon = result.get('icon', '')
    prefix = snapshot.get('component_root', component).rstrip('/') + '/'
    if isinstance(icon, str) and icon.startswith(prefix):
        result['icon'] = icon[len(prefix):]
    return result
