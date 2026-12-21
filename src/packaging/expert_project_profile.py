"""Untrusted-source, read-only project profile suggestions for Expert Mode.

Suggestions are not build/test/signing evidence. They never execute source code.
"""
from pathlib import Path

FIELD_NAMES = ('name', 'technology', 'entry', 'recipe', 'version', 'publisher', 'icon', 'app_id', 'url', 'test_recipe')
EDITABLE = ('name', 'entry', 'recipe', 'version', 'publisher', 'icon', 'app_id', 'url', 'test_recipe')


def context_key(app_id, mode, source):
    return (str(app_id or ''), str(mode or ''), str(source or '').strip())


def inspect_profile(source, *, mode='computer', include_icon=False, component=None):
    """Return read-only, source-derived hints; absent facts stay unknown.

    GitHub repositories must be inspected with the GitHub metadata reader,
    never treated as local filesystem paths. Remote inspection is performed
    by the caller's background worker, never in the Qt event loop.
    """
    raw = str(source or '').strip()
    if component is not None:
        from component_profile_preview import inspect_selected_profile
        return inspect_selected_profile(raw, mode=mode, include_icon=include_icon, component=component)
    data = {key: '' for key in FIELD_NAMES}
    if not raw:
        return data
    if mode == 'github':
        from github_repository_preview import preview_repository
        preview = preview_repository(raw, include_icon=True) if include_icon else preview_repository(raw)
        # Preserve the authoritative application choices, including an empty
        # list. Raw manifest roots are diagnostics, not selectable applications.
        for key in ('_source_components', '_application_components', '_rust_recipe_choices'):
            if key in preview:
                data[key] = preview[key]
        if preview.get('_auto_component'):
            data['_auto_component'] = preview['_auto_component']
        if isinstance(preview.get('_source_intelligence'), dict):
            data['_source_intelligence'] = preview['_source_intelligence']
        if include_icon:
            data['_commit'] = preview.get('commit_sha', '')
            data['_release_version'] = preview.get('_release_version', '')
            data['_composite'] = bool(preview.get('composite'))
            data['_icon_bytes'] = preview.get('_icon_bytes')
        for field in FIELD_NAMES:
            hint = preview.get(field)
            if isinstance(hint, str):
                data[field] = hint.strip()
        if preview.get('windows_package') == 'jpackage':
            data['windows_package'] = 'jpackage'
        if preview.get('_discovered_build_plan'):
            data['_discovered_build_plan'] = preview['_discovered_build_plan']
            if data['_discovered_build_plan'].startswith('PackPilot Setup · '):
                data['recipe'] = data['_discovered_build_plan'].removeprefix('PackPilot Setup · ')
                # Build recipe is a toolchain hint, not the project's technology.
                # Keep the source-derived technology consistent across local/GitHub.
        if type(preview.get('version_editable')) is bool:
            data['_version_editable'] = preview['version_editable']
            data['version'] = preview.get('source_version') or data['version']
        return data
    from package_form_metadata import preview_fields
    path = Path(raw).expanduser()
    from local_source_prepare import _path_has_link_component
    if not path.exists() or _path_has_link_component(path):
        raise ValueError('Kaynak bulunamadı veya bağlantı içeriyor')
    from archive_source import is_source_archive
    from zipfile import is_zipfile
    if path.is_file() and is_source_archive(path):
        from archive_metadata import preview_archive
        known = preview_archive(path, include_icon=include_icon)
    else:
        known = preview_fields(raw)
        if include_icon:
            from expert_source_identity import safe_project_icon, read_icon, read_archive_icon, read_folder_icon
            if known.get('icon'):
                icon = safe_project_icon(raw, suggested=known['icon'])
                if icon is not None:
                    try:
                        known['_icon_bytes'] = read_icon(icon)
                    except OSError:
                        pass
            if not known.get('_icon_bytes'):
                try:
                    known['_icon_bytes'] = read_archive_icon(raw) or read_folder_icon(raw)
                except OSError:
                    pass
    if include_icon:
        data['_composite'] = bool(known.get('composite'))
        data['_icon_bytes'] = known.get('_icon_bytes')
    if known.get('windows_package') == 'jpackage':
        data['windows_package'] = 'jpackage'
    for key in ('name', 'version', 'publisher', 'icon', 'app_id', 'url', 'entry', 'recipe', 'test_recipe'):
        value = known.get(key)
        if isinstance(value, str):
            data[key] = value.strip()
    for key in ('_native_name', '_source_intelligence', '_source_components', '_application_components', '_auto_component', '_component_root', '_profile_conflicts', '_metadata_partial', '_recipe_warning', '_version_editable',
                '_discovered_build_plan', '_discovered_test_plan'):
        if key in known:
            data[key] = known[key]
    display = known.get('display_name')
    if isinstance(display, str) and display and data['name']:
        if include_icon:
            data['_native_name'] = data['name']
        data['name'] = display
    engine = known.get('engine')
    if not isinstance(engine, str) or not (
            engine.startswith('Python + ') or 'Electron' in engine):
        engine = known.get('technology') or engine
    if isinstance(engine, str):
        data['technology'] = engine
    # Read-only recipe discovery runs on the profile inspection worker for
    # every local project, including catalogued and uncatalogued sources.
    # Actual tests and builds always rediscover and validate a fresh snapshot.
    from expert_recipe_preview import preview
    try:
        recipe = preview(path)
        if type(recipe.get('version_editable')) is bool:
            data['_version_editable'] = recipe['version_editable']
            data['version'] = recipe.get('source_version') or data['version']
        data['_discovered_build_plan'] = recipe['build']
        if recipe['build'].startswith('PackPilot Setup · '):
            data['recipe'] = recipe['build'].removeprefix('PackPilot Setup · ')
            # A PowerShell setup recipe does not change the detected app technology.
        data['_discovered_test_plan'] = recipe['tests']
        if recipe['tests'] and not data['test_recipe']:
            data['test_recipe'] = recipe['tests']
        if recipe['build'] and not data['recipe']:
            # Read-only description for the Expert stage; not an executable override.
            data['_build_recipe_label'] = recipe['build']
    except (OSError, ValueError, TypeError, KeyError, UnicodeError) as exc:
        data['_recipe_warning'] = str(exc)[:180]
    if known.get('_rust_recipe_choices'):
        data['_rust_recipe_choices'] = known['_rust_recipe_choices']
    if path.exists() and not known.get('composite') and ('_source_intelligence' not in known or known.get('_rust_recipe_choices')):
        try:
            from source_candidates import discover_candidates
            options = discover_candidates(raw)
            entries = options.get('python_entries') or ()
            recipes = options.get('dotnet_projects') or options.get('rust_recipes') or ()
            if len(entries) == 1 and not data['entry']:
                data['entry'] = str(entries[0])
            if len(recipes) == 1 and not data['recipe']:
                data['recipe'] = str(recipes[0])
        except (OSError, ValueError, TypeError, KeyError):
            pass
    return data


def merge_edits(detected, edits):
    """Preserve explicit edits without granting them verified-evidence status."""
    result = {key: str(detected.get(key) or '') for key in FIELD_NAMES}
    for key in EDITABLE:
        if key in edits and isinstance(edits[key], str):
            result[key] = edits[key]
    return result


def validation_problems(context, values, *, local_exists=True, payload_recipe=False,
                        source_version_locked=False):
    """Pure, side-effect-free stage-2 form validation, not build evidence."""
    issues = []
    if not context[2]:
        issues.append('Önce Kaynak Yönetimi bölümünde kaynak seçin.')
    elif context[1] == 'computer' and not local_exists:
        issues.append('Seçilen yerel kaynak artık mevcut değil.')
    if not payload_recipe and not str(values.get('name') or '').strip():
        issues.append('Uygulama adı boş.')
    if not (str(values.get('entry') or '').strip() or str(values.get('recipe') or '').strip()):
        issues.append('Giriş dosyası veya derleme tarifi belirtilmeli.')
    if source_version_locked and not str(values.get('version') or '').strip():
        issues.append('Özgün derleme betiği hedef sürümü kabul etmiyor ve kaynak sürümü belirlenemedi.')
    return issues
