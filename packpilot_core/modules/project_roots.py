"""Resolve a single wrapped project while preserving harmless documentation sidecars."""
from pathlib import Path, PurePosixPath

MARKERS = {'package.json','pyproject.toml','setup.py','requirements.txt','PACKAGE_INFO.json',
           'packpilot-package.json', 'windows-build.json', 'build-windows.ps1', 'pilotage-package.json','manifest.json','RELEASE-INFO.json','CMakeLists.txt','meson.build','build.ninja','pom.xml','build.gradle','build.gradle.kts','Cargo.toml','go.mod','pubspec.yaml',
           'composer.json','Gemfile','build.zig','mix.exs','stack.yaml'}
PROOFS = {'kaynak-sha256-manifest.json','kaynak-paketi-manifest.json','sha256sums','sha256sums.txt','checksums.txt'}
MARKERS.update({'pubspec.yml', 'Package.swift', 'Info.plist'})
MARKERS.add('project.godot')


def proof(name):
    """Recognize documentation/checksum files next to a unique project folder.

    Never treat arbitrary source files or a second project directory as sidecars.
    Sidecars remain in the archive; this predicate only selects the project root.
    """
    lower = name.casefold()
    if lower in PROOFS or lower.endswith('.sha256'):
        return True
    if lower in {'readme.md', 'readme.txt', 'license', 'license.txt',
                 'changelog.md', 'changelog.txt', 'release-notes.md',
                 'release-notes.txt'}:
        return True
    return lower.endswith(('-notu.txt', '-notes.txt', '-release-notes.txt'))


def has_marker(names):
    return bool(set(names) & MARKERS) or any(
        name.lower().endswith((
            '.csproj', '.fsproj', '.vbproj', '.sln', '.slnx', '.vcxproj', '.pro',
            '.uproject', '.yyp', '.dproj', '.lpi', '.cabal', '.rockspec', '.nimble',
        ))
        for name in names
    )


def has_unity_settings(root):
    from local_source_prepare import _path_has_link_component
    marker = root / 'ProjectSettings' / 'ProjectSettings.asset'
    return not _path_has_link_component(marker) and marker.is_file()


def has_installer_directory(root):
    from local_source_prepare import _path_has_link_component

    installer = root / 'installer'
    return (not _path_has_link_component(installer)
            and (installer / 'build-windows.ps1').is_file())


def release_wrapper(sidecars, read_release):
    import json
    try:
        raw = read_release()
        if len(raw) > 128 * 1024:
            return False
        info = json.loads(raw.decode('utf-8-sig'))
        filename = info['installer']['filename']
        return (isinstance(filename, str) and filename.lower().endswith('.exe')
                and filename in sidecars and all(
                    name == filename or name.casefold() == 'basla.txt' or proof(name)
                    for name in sidecars))
    except (OSError, ValueError, TypeError, KeyError):
        return False


def resolve_project_root(source):
    from local_source_prepare import _path_has_link_component
    root = Path(source).expanduser().absolute()
    original = root
    for _ in range(12):
        if _path_has_link_component(root):
            raise ValueError('Proje kökü bağlantı içeremez.')
        children = [p for p in root.iterdir() if p.name != '__MACOSX']
        files = [p for p in children if p.is_file()]
        if has_marker([p.name for p in files]) or has_installer_directory(root) or has_unity_settings(root):
            return root
        folders = [p for p in children if p.is_dir()]
        if len(folders) != 1:
            return original
        if any(not proof(p.name) for p in files):
            info = folders[0] / 'RELEASE-INFO.json'
            if (_path_has_link_component(info) or any(_path_has_link_component(p) for p in files)
                    or not info.is_file() or info.stat().st_size > 128 * 1024
                    or not release_wrapper({p.name for p in files}, info.read_bytes)):
                return original
        root = folders[0]
    raise ValueError('Proje sarmalayıcısı çok derin.')


def zip_project_entries(archive):
    if len(archive.infolist()) > 20000:
        raise ValueError('ZIP çok fazla dosya içeriyor.')
    entries = {}
    for item in archive.infolist():
        name = item.filename.replace('\\', '/')
        if name.endswith('/') or name.startswith('__MACOSX/'):
            continue
        path = PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or ':' in name:
            raise ValueError('ZIP içinde güvensiz yol var.')
        if path in entries:
            raise ValueError('ZIP içinde yinelenen yol var.')
        entries[path] = item
    original_entries = entries
    prefix = PurePosixPath()
    for _ in range(12):
        direct = [p.name for p in entries if len(p.parts) == 1]
        if (has_marker(direct) or PurePosixPath('installer/build-windows.ps1') in entries
                or PurePosixPath('ProjectSettings/ProjectSettings.asset') in entries):
            break
        roots = {p.parts[0] for p in entries if len(p.parts) > 1}
        if len(roots) != 1:
            if prefix != PurePosixPath() and any(has_marker([path.name]) for path in entries):
                return prefix, entries
            return PurePosixPath(), original_entries
        folder = next(iter(roots))
        if any(not proof(name) for name in direct):
            info = entries.get(PurePosixPath(folder, 'RELEASE-INFO.json'))
            if (info is None or info.file_size > 128 * 1024 or info.flag_bits & 1
                    or not release_wrapper(set(direct), lambda: archive.read(info))):
                return PurePosixPath(), original_entries
        prefix /= folder
        entries = {PurePosixPath(*p.parts[1:]): item for p,item in entries.items() if len(p.parts) > 1}
    return prefix, entries
