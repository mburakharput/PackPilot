"""Source archive validation, safe extraction, and project preview service.

Extracted from generic_exe.py into packpilot_core/services for modular ownership.
"""
import json
import os
from pathlib import Path
import re
import shutil
import stat
import zipfile

from local_source_prepare import project_root_for_entry
from archive_source import is_source_archive, convert_to_zip
from packpilot_core.modules.path_safety import resolve_existing

REPO = re.compile(r'(?:https://github\.com/)?([A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+?)(?:\.git)?/?\Z')


def repository(value):
    match = REPO.fullmatch(value.strip())
    if not match or match[1].split('/')[1] in {'.', '..'}:
        raise ValueError('GitHub için sahip/depo veya https://github.com/sahip/depo girin.')
    return match[1]


def checked_file(root, relative):
    raw = root / relative
    target = resolve_existing(raw)
    if not target.is_relative_to(root) or raw.is_symlink() or not target.is_file():
        raise ValueError('Dosya proje klasörünün içinde olmalı.')
    return target


def choose_entry(source, explicit):
    if explicit:
        candidates = [checked_file(source, explicit)]
    else:
        candidates = [source / name for name in ('main.py', 'app.py', '__main__.py')
                      if (source / name).is_file()]
        if not candidates:
            from source_candidates import discover_candidates
            candidates = [checked_file(source, relative)
                          for relative in discover_candidates(source)['python_entries']]
        if not candidates:
            candidates = sorted(p for p in source.glob('*.py')
                                if not p.name.startswith(('test_', 'setup', 'conftest')))
    if len(candidates) != 1 or candidates[0].suffix.lower() != '.py':
        raise ValueError('Tek Python başlangıç dosyası belirlenemedi. Proje içindeki .py yolunu girin.')
    return candidates[0]


def is_reserved(name):
    """Check Windows device names even when the source is inspected on Linux.

    The target artifact is Windows-only; host OS path rules must not decide
    whether a user-supplied ZIP is safe to extract on Windows.
    """
    if os.path.isreserved(name) if hasattr(os.path, 'isreserved') else False:
        return True
    stem = str(name).split('.', 1)[0].rstrip(' .').upper()
    return (stem in {'CON', 'PRN', 'AUX', 'NUL'} or
            bool(re.fullmatch(r'(?:COM|LPT)[1-9¹²³]', stem)))


def validate_zip_inventory(archive):
    """Shared read-only validation used before preview and before extraction."""
    members = archive.infolist()
    if len(members) > 20000 or sum(item.file_size for item in members) > 2 * 1024**3:
        raise ValueError('ZIP çok büyük. Proje klasörünü doğrudan seçin.')
    seen, spelling, kinds = set(), {}, {}
    for item in members:
        raw = item.orig_filename.replace('\\', '/')
        path = item.filename.replace('\\', '/')
        parts = path.removesuffix('/').split('/')
        mode = stat.S_IFMT(item.external_attr >> 16)
        if (raw != path or mode not in (0, stat.S_IFREG, stat.S_IFDIR)
                or item.flag_bits & 1 or any(
                    not part or part in ('.', '..') or part.endswith((' ', '.'))
                    or is_reserved(part) or any(ord(c) < 32 or c in '<>:"\\|?*' for c in part)
                    for part in parts)):
            raise ValueError('ZIP içinde güvenli olmayan dosya yolu veya bağlantı var.')
        normalized = '/'.join(parts).casefold()
        if normalized in seen:
            raise ValueError('ZIP içinde aynı dosya yolu birden çok kez kullanılmış.')
        seen.add(normalized)
        for index in range(1, len(parts) + 1):
            prefix = '/'.join(parts[:index])
            if spelling.setdefault(prefix.casefold(), prefix) != prefix:
                raise ValueError('ZIP içinde harf büyüklüğü farklı çakışan yollar var.')
            directory = index < len(parts) or path.endswith('/')
            if prefix.casefold() in kinds and kinds[prefix.casefold()] != directory:
                raise ValueError('ZIP içinde dosya ve klasör yolları çakışıyor.')
            kinds[prefix.casefold()] = directory
    return members


def unpack_project(archive_path, workspace_path):
    """Extract into an owned directory after checking the entire ZIP inventory."""
    if not zipfile.is_zipfile(archive_path):
        archive_path = convert_to_zip(archive_path, workspace_path / 'converted-source.zip')
    extracted = workspace_path / 'archive'
    extracted.mkdir()
    with zipfile.ZipFile(archive_path) as archive:
        members = validate_zip_inventory(archive)
        for item in members:
            path = item.filename.replace('\\', '/')
            target = extracted.joinpath(*path.removesuffix('/').split('/'))
            if path.endswith('/'):
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(item) as incoming, target.open('xb') as outgoing:
                    shutil.copyfileobj(incoming, outgoing)
    children = [path for path in extracted.iterdir() if path.name != '__MACOSX']
    if not children:
        raise ValueError('ZIP içinde proje dosyası bulunamadı.')
    from project_roots import has_installer_directory, resolve_project_root
    while len(children) == 1 and children[0].is_dir() and not has_installer_directory(extracted):
        extracted = children[0]
        children = list(extracted.iterdir())
    return resolve_project_root(extracted)


def package_name(value):
    name = value.strip()
    if name.lower().endswith('.exe'):
        name = name[:-4].rstrip()
    if (not name or len(name) > 64 or name.endswith('.') or is_reserved(name + '.exe')
            or any(ord(char) < 32 or char in '<>:"/\\|?*' for char in name)):
        raise ValueError('Paket adı 1–64 karakter olmalı ve Windows dosya adı kurallarına uymalı. Örnek: Benim Projem.')
    return name


def zip_project_entries(archive):
    from project_roots import zip_project_entries as inspect_entries
    return inspect_entries(archive)


def preview_project_type(path):
    """Preview local source technology without executing code or unpacking a ZIP."""
    from pathlib import PurePosixPath
    from technology_detection import detect_project

    path = Path(path).expanduser()
    if is_source_archive(path) and not zipfile.is_zipfile(path):
        from archive_source import archive_names
        names = archive_names(path)
        if any(Path(name).suffix.lower() == '.py' for name in names):
            return 'python'
        if any(Path(name).suffix.lower() == '.csproj' for name in names):
            return 'dotnet'
        return 'unknown'
    if is_source_archive(path):
        with zipfile.ZipFile(path) as archive:
            _, entries = zip_project_entries(archive)
            root = {item.name for item in entries if len(item.parts) == 1}
            from electron_project import inspect_reader
            names = {str(name) for name in entries}
            def read_small(name):
                item = entries[PurePosixPath(name)]
                if item.file_size > 128 * 1024 or item.flag_bits & 1:
                    raise ValueError('Electron metaverisi çok büyük veya şifreli.')
                return archive.read(item)
            if inspect_reader(names, read_small):
                return 'electron'
            tauri_archive = any(base + 'Cargo.toml' in names and any(base + config in names for config in ('tauri.conf.json', 'tauri.conf.json5', 'Tauri.toml')) for base in ('', 'src-tauri/'))

            def metadata(filename):
                item = entries.get(PurePosixPath(filename))
                if item is None or item.file_size > 128 * 1024 or item.flag_bits & 1:
                    return {}
                data = json.loads(archive.read(item).decode('utf-8-sig'))
                return data if isinstance(data, dict) else {}

            from rust_source_context import choose_manifest, TAURI_NAMES
            declaration = metadata('packpilot-package.json') or metadata('pilotage-package.json')
            settings = declaration.get('rust', {})
            if not isinstance(settings, dict):
                settings = {}
            try:
                rust_manifest = choose_manifest(names, settings)
            except ValueError:
                rust_manifest = None
            if rust_manifest:
                tauri_archive = tauri_archive or any(str(PurePosixPath(rust_manifest).with_name(n)) in names for n in TAURI_NAMES)
                if settings.get('manifest'):
                    return 'rust'
            kinds = set()
            if metadata('manifest.json').get('manifest_version') in (2, 3):
                kinds.add('browser-extension')
            if 'package.json' in root and 'browser-extension' not in kinds:
                package = metadata('package.json')
                deps = {key for group in ('dependencies', 'devDependencies', 'optionalDependencies')
                        for key in (package[group] if isinstance(package.get(group), dict) else {})}
                kinds.add('electron' if any(key == 'electron' or key.startswith('@electron-forge/')
                                            for key in deps) else
                          'web' if deps.intersection({'next', 'react', 'vue', 'vite'}) else 'node')
            if root.intersection({'requirements.txt', 'pyproject.toml', 'setup.py'}) or any(
                    name.endswith(('.py', '.spec')) for name in root) and not kinds:
                kinds.add('python')
            if 'Cargo.toml' in root:
                kinds.add('rust')
            if 'CMakeLists.txt' in root:
                kinds.add('cpp')
            if any(name.suffix.lower() == '.csproj' for name in entries):
                kinds.add('dotnet')
            if root.intersection({'pom.xml', 'build.gradle', 'build.gradle.kts'}):
                kinds.add('java')
            if 'Cargo.toml' in root and 'electron' in kinds and kinds <= {'rust', 'electron', 'web', 'node'}:
                declaration = metadata('packpilot-package.json') or metadata('pilotage-package.json')
                if isinstance(declaration.get('rust'), dict) and declaration['rust'].get('artifact') == 'electron':
                    return 'electron'
            if 'Cargo.toml' in root and kinds <= {'rust', 'python', 'node', 'web'}:
                from rust_windows_adapter import inventory_hints
                hints = inventory_hints(names, read_small)
                if any('#' + mode + ':' in hints.get('recipe', '') for mode in ('trunk', 'maturin', 'napi', 'neon', 'dioxus-web', 'leptos-ssr')):
                    return 'rust'
            if tauri_archive:
                kinds.add('rust')
                if kinds <= {'rust', 'node', 'web'}:
                    return 'rust'
            return next(iter(kinds)) if len(kinds) == 1 else 'multiple' if kinds else 'unknown'
    if path.is_file() and path.suffix.lower() == '.py':
        return 'python'
    root = path if path.is_dir() else project_root_for_entry(path)
    kind = detect_project(root)['primary']
    return 'python' if kind == 'unknown' and any(root.glob('*.py')) else kind


def suggest_package_name(path):
    """Read small project metadata files without executing or extracting source."""
    import tomllib
    from pathlib import PurePosixPath

    path = Path(path).expanduser()
    from package_form_metadata import preview_fields
    desktop_name = preview_fields(str(path)).get('name')
    if desktop_name:
        return package_name(desktop_name)
    fields = {
        'PACKAGE_INFO.json': ('name',),
        'package.json': ('productName', 'name'),
        'manifest.json': ('name',),
        'pyproject.toml': ('name',),
    }

    def name_from(read, available):
        for filename, keys in fields.items():
            if filename not in available:
                continue
            try:
                raw = read(filename)
                if not raw:
                    continue
                data = (tomllib.loads(raw.decode('utf-8-sig')).get('project', {})
                        if filename.endswith('.toml') else json.loads(raw.decode('utf-8-sig')))
                for key in keys:
                    value = data.get(key)
                    if isinstance(value, str) and not value.startswith('__MSG_'):
                        return package_name(value.rsplit('/', 1)[-1] if filename == 'package.json' else value)
            except (OSError, ValueError, AttributeError):
                continue
        return None

    try:
        if path.is_file() and path.suffix.lower() == '.zip':
            with zipfile.ZipFile(path) as archive:
                prefix, entries = zip_project_entries(archive)
                def read_zip(filename):
                    item = entries[PurePosixPath(filename)]
                    if item.file_size <= 128 * 1024 and not item.flag_bits & 1:
                        return archive.read(item)
                found = name_from(read_zip, {str(name) for name in entries})
                return found or package_name(prefix.name or path.stem)
        if path.is_dir() or path.is_file():
            root = path if path.is_dir() else project_root_for_entry(path)
            def read_local(filename):
                candidate = root / filename
                if not candidate.is_symlink():
                    with candidate.open('rb') as stream:
                        data = stream.read(128 * 1024 + 1)
                    if len(data) <= 128 * 1024:
                        return data
            found = name_from(read_local, fields)
            return found or package_name(path.name if path.is_dir() else path.stem)
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, IndexError):
        pass
    return None
