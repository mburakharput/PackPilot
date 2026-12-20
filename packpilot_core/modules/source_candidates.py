"""Safe read-only entry/recipe discovery for the common package form."""
import os
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, BadZipFile

_EXCLUDE = {'.git', '.venv', 'venv', 'node_modules', 'dist', 'build', 'obj', '__pycache__', 'target'}


def _entries_from_paths(names, *, wrapped=False):
    entries = sorted({str(n).replace('\\', '/') for n in names
                      if not any(x in _EXCLUDE or x == 'bin' for x in PurePosixPath(str(n).replace('\\', '/')).parts)})
    # Local archives commonly contain a single wrapping project directory.
    parts = [PurePosixPath(n).parts for n in entries]
    if wrapped and parts and all(len(p) > 1 and p[0] == parts[0][0] for p in parts):
        entries = ['/'.join(p[1:]) for p in parts]
    python = [n for n in entries if PurePosixPath(n).suffix == '.py'
              and PurePosixPath(n).name in ('main.py', 'app.py', '__main__.py')]
    dotnet = [n for n in entries if PurePosixPath(n).suffix.lower() == '.csproj'
              and not is_dotnet_test_path(n)]
    specs = [n for n in entries if PurePosixPath(n).suffix.casefold() == '.spec']
    return {'python_entries': python, 'python_specs': specs, 'dotnet_projects': dotnet,
            'selection_required': any(len(items) > 1 for items in (python, specs, dotnet))}


def is_dotnet_test_path(path):
    project = PurePosixPath(str(path).replace(chr(92), '/'))
    return ('test' in project.stem.casefold()
            or any(part.casefold() in ('test', 'tests') for part in project.parts[:-1]))


def is_dotnet_test_project(root, project):
    if is_dotnet_test_path(project.relative_to(root)):
        return True
    return any(
        (tag == 'IsTestProject' and (node.text or '').strip().casefold() == 'true')
        or (tag == 'PackageReference' and node.get('Include', '').casefold() == 'microsoft.net.test.sdk')
        for tag, node in dotnet_project_elements(project))


def dotnet_project_elements(project):
    from xml.etree import ElementTree
    from local_source_prepare import _path_has_link_component
    if _path_has_link_component(project):
        raise ValueError('.NET proje tarifi bağlantı içeremez.')
    if project.stat().st_size > 256 * 1024:
        return ()
    try:
        xml = ElementTree.fromstring(project.read_bytes())
    except ElementTree.ParseError:
        return ()
    return [(node.tag.rsplit('}', 1)[-1], node) for node in xml.iter()]


def dotnet_desktop_target_issue(project):
    elements = dotnet_project_elements(project)
    if not any(tag in ('UseWPF', 'UseWindowsForms') and
               (node.text or '').strip().casefold() == 'true' for tag, node in elements):
        return None
    targets = {(node.text or '').strip().casefold()
               for tag, node in elements if tag in ('TargetFramework', 'TargetFrameworks')}
    if not targets:  # Older projects may declare TargetFrameworkVersion.
        return None
    if len(targets) != 1 or ';' in next(iter(targets)):
        return 'WPF/WinForms paketi için tek bir Windows hedef çerçevesi gerekli.'
    target = next(iter(targets))
    if target.startswith('net') and '.' in target and '-windows' not in target and '$(' not in target:
        return 'WPF/WinForms projesinin hedef çerçevesi Windows olmalı.'
    return None

def discover_candidates(source):
    """No execution, unpacking, network or mutation; symlinks never traversed."""
    from archive_source import is_source_archive, archive_names
    from zipfile import is_zipfile
    source = Path(source).expanduser()
    if is_source_archive(source) and not is_zipfile(source):
        return _entries_from_paths(archive_names(source), wrapped=True)
    if source.is_file() and source.suffix.lower() == '.zip':
        with ZipFile(source) as z:
            from generic_exe import validate_zip_inventory
            validate_zip_inventory(z)
            from project_roots import zip_project_entries
            _, entries = zip_project_entries(z)
            files = [str(name) for name in entries]
            if len(files) > 20000:
                raise ValueError('ZIP çok fazla dosya içeriyor')
            result = _entries_from_paths(files, wrapped=True)
            if any(PurePosixPath(n).name == 'Cargo.toml' for n in files):
                from rust_windows_adapter import inventory_hints, LIMIT
                def read(name):
                    item = entries[PurePosixPath(name)]
                    if item.file_size > LIMIT or item.flag_bits & 1:
                        raise ValueError('Rust manifesti güvenli değil.')
                    return z.read(item)
                result['rust_recipes'] = inventory_hints(files, read).get('rust_recipes', [])
                result['selection_required'] = result['selection_required'] or len(result['rust_recipes']) > 1
        return result
    if source.is_file() and source.suffix.lower() == '.py' and not source.is_symlink():
        from local_source_prepare import PROJECT_MARKERS, project_root_for_entry

        source = source.resolve()
        project = project_root_for_entry(source)
        relative = (source.relative_to(project).as_posix()
                    if any((project / marker).exists() for marker in PROJECT_MARKERS)
                    else source.name)
        return {'python_entries': [relative], 'python_specs': [], 'dotnet_projects': [], 'selection_required': False}
    if source.is_dir():
        from project_roots import resolve_project_root
        source = resolve_project_root(source)
        files = []
        # Path.rglob visits the entire node_modules/.git/venv tree before the
        # previous filter runs. Prune excluded directories *before* descending.
        # Large local repositories remain bounded and never follow links.
        for current, directories, filenames in os.walk(source, topdown=True, followlinks=False):
            folder = Path(current)
            depth = len(folder.relative_to(source).parts)
            if depth >= 8:
                directories[:] = []
            else:
                directories[:] = [name for name in directories
                                  if name not in _EXCLUDE
                                  and not (folder / name).is_symlink()]
            for filename in filenames:
                item = folder / filename
                if item.is_symlink() or not item.is_file():
                    continue
                relative = item.relative_to(source)
                if len(relative.parts) > 8:
                    continue
                files.append(relative.as_posix())
                if len(files) > 20000:
                    raise ValueError('Kaynak klasörü çok fazla dosya içeriyor')
        result = _entries_from_paths(files)
        result['dotnet_projects'] = [name for name in result['dotnet_projects']
                                     if not is_dotnet_test_project(source, source / name)]
        from rust_windows_adapter import recipes as rust_recipes
        if any(PurePosixPath(n).name == 'Cargo.toml' for n in files):
            result['rust_recipes'] = rust_recipes(source)
        result['selection_required'] = len(result.get('rust_recipes', ())) > 1 or any(len(result[key]) > 1
                                           for key in ('python_entries', 'python_specs', 'dotnet_projects'))
        return result
    return {'python_entries': [], 'python_specs': [], 'dotnet_projects': [], 'selection_required': False}
