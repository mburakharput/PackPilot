"""Safe read-only entry/recipe discovery for the common package form."""
import os
from pathlib import Path, PurePosixPath
from zipfile import ZipFile, BadZipFile

_EXCLUDE = {'.git', '.venv', 'venv', 'node_modules', 'dist', 'build', 'bin', 'obj', '__pycache__'}


def _entries_from_paths(names, *, wrapped=False):
    entries = sorted({str(n).replace('\\', '/') for n in names
                      if not any(x in _EXCLUDE for x in PurePosixPath(str(n).replace('\\', '/')).parts)})
    # Local archives commonly contain a single wrapping project directory.
    parts = [PurePosixPath(n).parts for n in entries]
    if wrapped and parts and all(len(p) > 1 and p[0] == parts[0][0] for p in parts):
        entries = ['/'.join(p[1:]) for p in parts]
    python = [n for n in entries if PurePosixPath(n).suffix == '.py'
              and PurePosixPath(n).name in ('main.py', 'app.py', '__main__.py')]
    dotnet = [n for n in entries if PurePosixPath(n).suffix == '.csproj']
    # Never silently choose when two similarly plausible entry points exist.
    return {'python_entries': python, 'dotnet_projects': dotnet,
            'selection_required': len(python) > 1 or len(dotnet) > 1}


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
        return _entries_from_paths(files, wrapped=True)
    if source.is_file() and source.suffix.lower() == '.py' and not source.is_symlink():
        from local_source_prepare import PROJECT_MARKERS, project_root_for_entry

        source = source.resolve()
        project = project_root_for_entry(source)
        relative = (source.relative_to(project).as_posix()
                    if any((project / marker).exists() for marker in PROJECT_MARKERS)
                    else source.name)
        return {'python_entries': [relative], 'dotnet_projects': [], 'selection_required': False}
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
        return _entries_from_paths(files)
    return {'python_entries': [], 'dotnet_projects': [], 'selection_required': False}
