"""Bounded metadata preview without extracting an archive or executing project code."""
import json
import tomllib
from pathlib import PurePosixPath
from zipfile import ZipFile


def preview_archive(path, *, include_icon=False):
    from project_roots import zip_project_entries
    from electron_project import inspect_reader
    with ZipFile(path) as archive:
        from generic_exe import validate_zip_inventory
        validate_zip_inventory(archive)
        _, entries = zip_project_entries(archive)
        names = {str(name) for name in entries}
        def read(name):
            item = entries[PurePosixPath(name)]
            if item.file_size > 128*1024 or item.flag_bits & 1:
                raise ValueError('Arşiv metaverisi güvenli okuma sınırını aşıyor.')
            return archive.read(item)
        def obj(name):
            value = json.loads(read(name).decode('utf-8-sig')) if name in names else {}
            return value if isinstance(value,dict) else {}
        config, package, info = (obj('packpilot-package.json') or obj('pilotage-package.json')), obj('package.json'), obj('PACKAGE_INFO.json')
        pyproject = {}
        if 'pyproject.toml' in names:
            try:
                pyproject = tomllib.loads(read('pyproject.toml').decode('utf-8-sig'))
            except (UnicodeError, ValueError, tomllib.TOMLDecodeError):
                pass
        python_project = pyproject.get('project') if isinstance(pyproject.get('project'), dict) else {}
        poetry = pyproject.get('tool', {}).get('poetry', {}) if isinstance(pyproject.get('tool'), dict) else {}
        if not isinstance(poetry, dict):
            poetry = {}

        desktop = inspect_reader(names,read)
        from source_profile_hints import declared_hints
        script_hints = declared_hints(package, names, desktop=desktop)
        result = dict(script_hints)
        if desktop:
            result.update({key:desktop.get(key) or '' for key in ('name','version','publisher','url','app_id')})
            result['display_name'] = desktop.get('display_name') or ''
            result['engine'] = 'Next.js + Electron' if desktop['nextjs'] else 'Electron'
        elif any('next' in package.get(group,{}) for group in ('dependencies','devDependencies') if isinstance(package.get(group,{}),dict)):
            result['engine']='Next.js'
        result.setdefault('name', info.get('name') or package.get('productName') or
                          package.get('name') or python_project.get('name') or
                          poetry.get('name') or '')
        if not result.get('engine') and ('pyproject.toml' in names or 'requirements.txt' in names or
                                        'setup.py' in names or 'main.py' in names):
            result['engine'] = 'Python'

        result.setdefault('version', info.get('version') or package.get('version') or
                          python_project.get('version') or poetry.get('version') or '')
        if not result.get('publisher'):
            authors = python_project.get('authors') or poetry.get('authors') or []
            if isinstance(authors, list) and authors:
                first = authors[0]
                result['publisher'] = (first.get('name', '') if isinstance(first, dict)
                                       else first if isinstance(first, str) else '')

        if not result.get('version') and 'VERSION.txt' in names:
            result['version'] = read('VERSION.txt').decode('utf-8-sig').strip()
        human_name = config.get('display_name') or config.get('name')
        if isinstance(human_name, str) and human_name.strip():
            result['name'] = human_name.strip()
            result.pop('display_name', None)
        for target, key in (('publisher','owner'),('url','url'),('app_id','app_id'),('license_file','license_file')):
            if isinstance(config.get(key),str): result[target]=config[key]
        from project_icon_discovery import discover
        icon = discover(names, read, desktop)
        if icon: result['icon']=icon
        from source_manifest_readers import decode_manifest, relevant_manifests
        from source_manifest_profile import declared_profile
        allowed = relevant_manifests(names)
        def manifest_reader(name):
            if name not in allowed or name not in names:
                raise KeyError(name)
            return decode_manifest(name, read(name))
        hints = declared_profile(names, manifest_reader)
        result.update({key: value for key, value in hints.items() if value and not result.get(key)})
        if hints.get('composite'):
            result.update(hints)
        result = {key: value for key, value in result.items() if isinstance(value, str) and value}
        if include_icon and result.get('icon'):
            from expert_source_identity import ALLOWED, MAX_ICON_BYTES
            icon = PurePosixPath(result['icon'])
            item = entries.get(icon)
            if item and icon.suffix.lower() in ALLOWED and item.file_size <= MAX_ICON_BYTES:
                result['_icon_bytes'] = archive.read(item)
        return result
