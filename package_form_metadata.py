"""Read-only form suggestions; no download, extraction or project execution."""
import json
from pathlib import Path


def preview_fields(raw):
    result = {}
    try:
        path = Path(raw).expanduser()
        if not raw or not path.exists():
            from generic_exe import repository
            github = repository(raw)
            return {'publisher': github.split('/')[0], 'url': 'https://github.com/' + github}
        if path.is_file():
            from archive_source import is_source_archive
            if is_source_archive(path):
                from zipfile import is_zipfile
                if is_zipfile(path):
                    from archive_metadata import preview_archive
                    return preview_archive(path)
                return result
            from local_source_prepare import project_root_for_entry
            path = project_root_for_entry(path)
        from local_source_prepare import _path_has_link_component
        if _path_has_link_component(path):
            return result
        from project_roots import resolve_project_root
        path = resolve_project_root(path)
        from electron_project import inspect_project
        desktop = inspect_project(path)
        from project_technology_label import local_label
        from technology_detection import detect_project
        result['engine']=local_label(path,detect_project(path)['primary'])
        # Read Python's declarative project identity without executing source.
        pyproject_path = path / 'pyproject.toml'
        if (pyproject_path.is_file() and not _path_has_link_component(pyproject_path)
                and pyproject_path.stat().st_size <= 128 * 1024):
            import tomllib
            try:
                pyproject = tomllib.loads(pyproject_path.read_text(encoding='utf-8-sig'))
                project = pyproject.get('project', {})
                if not isinstance(project, dict):
                    project = {}
                poetry = pyproject.get('tool', {}).get('poetry', {})
                if not isinstance(poetry, dict):
                    poetry = {}
                for key in ('name', 'version'):
                    candidate = project.get(key) or poetry.get(key)
                    if isinstance(candidate, str) and candidate.strip():
                        result[key] = candidate.strip()
                authors = project.get('authors') or poetry.get('authors') or []
                if authors and isinstance(authors, list):
                    author = authors[0]
                    candidate = author.get('name') if isinstance(author, dict) else author
                    if isinstance(candidate, str):
                        result['publisher'] = candidate.strip()
            except (OSError, UnicodeError, ValueError, TypeError, AttributeError):
                pass

        if desktop:
            result.update({key:desktop.get(key) or '' for key in ('name','version','publisher','url','app_id')})
            result['display_name'] = desktop.get('display_name') or ''
            # Electron's entry comes from an existing declarative desktop file.
            if isinstance(desktop.get('entry'), str):
                result['entry'] = desktop['entry']
        # Root package.json is another safe source for Electron/Node identity.
        package_path = path / 'package.json'
        if (package_path.is_file() and not _path_has_link_component(package_path)
                and package_path.stat().st_size <= 128 * 1024):
            try:
                package = json.loads(package_path.read_text(encoding='utf-8-sig'))
                if isinstance(package, dict):
                    from source_profile_hints import declared_hints
                    existing = [str(name) for name in
                                (package.get('main'), desktop.get('entry') if desktop else None)
                                if isinstance(name, str) and name and
                                (path / name).is_file() and
                                not _path_has_link_component(path / name)]
                    # The shared helper also rejects unsafe relative entries.
                    result.update(declared_hints(package, existing, desktop=desktop))
                    author = package.get('author')
                    if isinstance(author, dict):
                        author = author.get('name')
                    if not result.get('publisher') and isinstance(author, str):
                        result['publisher'] = author.strip()
            except (OSError, UnicodeError, ValueError, TypeError):
                pass
        config_path = (path / 'packpilot-package.json' if (path / 'packpilot-package.json').exists() else path / 'pilotage-package.json')
        config = {}
        if config_path.is_file() and not _path_has_link_component(config_path) and config_path.stat().st_size <= 128 * 1024:
            config = json.loads(config_path.read_text(encoding='utf-8-sig'))
        human_name = config.get('display_name') or config.get('name')
        if isinstance(human_name, str) and human_name.strip():
            result['name'] = human_name.strip()
            result.pop('display_name', None)
        for key, source in (('publisher', 'owner'), ('url', 'url'), ('app_id', 'app_id')):
            value = config.get(source)
            if isinstance(value, str):
                result[key] = value
        # Shared read-only manifest suggestions across folder, ZIP, GitHub.
        # Earlier source-specific identity fields remain authoritative.
        from source_manifest_readers import local_profile
        from technology_detection import _project_files
        from itertools import islice
        candidate_paths = {p.relative_to(path).as_posix() for p in islice(_project_files(path), 20001)
                           if not _path_has_link_component(p)}
        if len(candidate_paths) > 20000:
            return result
        manifest_hints = local_profile(path, candidate_paths)
        for field, value in manifest_hints.items():
            if not result.get(field) and value:
                result[field] = value
        if manifest_hints.get('composite'):
            result.update(manifest_hints)
            result['engine'] = manifest_hints['technology']
        from generic_windows_setup import resolve_version, choose_icon
        try:
            result['version'] = result.get('version') or resolve_version(path, '')
        except ValueError:
            pass
        icon = path / result['icon'] if result.get('icon') else choose_icon(path, None)
        if icon.is_relative_to(path) and not _path_has_link_component(icon) and icon.is_file():
            result['icon'] = str(icon)
        from packaging_contract import identity
        try:
            metadata = identity(path, path.name, result.get('version', '0.0.0'), result.get('publisher',''),
                                project_url=result.get('url',''), app_id=result.get('app_id',''))
            result.update({key: metadata[key] or '' for key in ('publisher', 'url', 'app_id', 'license_file')})
        except ValueError:
            pass  # Partial known values remain useful when required fields are missing.
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return result
