"""Deterministic, conservative output-tree policy for disposable build workspaces.

Source inputs are immutable. Tool outputs belong only under roots derived from
recognized project manifests and the build technology. This is not an extension
or filename allowlist, and does not authorize overwriting an existing input.
"""
from pathlib import Path, PurePosixPath
import os
from local_source_prepare import _path_has_link_component, SOURCE_RELEASE_PACKAGE, SOURCE_RELEASE_MARKERS

OUTPUT_NAMES = {
    'python': ('build', 'dist'),
    'dotnet': ('bin', 'obj'),
    'java': ('target', 'build', '.gradle'),
    'rust': ('target', 'dist', 'build', 'out'),
    'cpp': ('build', 'cmake-build', 'cmake-build-debug', 'cmake-build-release'),
    'node': ('dist', 'out', '.next', 'build'),
    'electron': ('dist', 'out', '.next', 'build'),
    'web': ('dist', 'out', '.next', 'build'),
    'browser-extension': ('dist', 'out', 'build'),
    'windows-suite': ('build-windows', 'build', 'dist', 'release'),
    'source-windows-setup': ('build', 'build-metadata', 'dist', 'out', 'release'),
}

PROJECT_MARKERS = frozenset({
    'package.json', 'pyproject.toml', 'setup.py', 'setup.cfg',
    'pom.xml', 'build.gradle', 'build.gradle.kts', 'settings.gradle',
    'settings.gradle.kts', 'CMakeLists.txt', 'Cargo.toml', 'go.mod',
    'pubspec.yaml', 'Makefile',
})
PROJECT_SUFFIXES = ('.csproj', '.fsproj', '.vbproj', '.vcxproj', '.spec')


def declared_output_roots(files, technology):
    """Roots must be derived from the initial immutable source manifest."""
    names = OUTPUT_NAMES.get(technology, ())
    project_roots = {PurePosixPath('.')}
    for name in files:
        p = PurePosixPath(name)
        if (p.name in PROJECT_MARKERS or p.name.endswith(PROJECT_SUFFIXES)):
            project_roots.add(p.parent)
    roots = {(root / folder).as_posix().lstrip('./')
             for root in project_roots for folder in names}
    if technology == 'source-windows-setup':
        roots.update((PurePosixPath(name).parent / 'target').as_posix() for name in files
                     if PurePosixPath(name).name == 'Cargo.toml')
    # A discovered source-Windows-Setup recipe can legitimately stage its
    # installer inputs under build-windows/. Do not authorize that directory
    # based on its name alone: require both the original build entrypoint and
    # an original Inno Setup recipe in the immutable source manifest.
    # These are root-level outputs of the reviewed pipeline; never arbitrary
    # directories named build-windows under src/ or unrecognized subprojects.
    recipe_dirs = {PurePosixPath(f).parent for f in files
                   if f in ('installer/build-windows.ps1', 'build-windows.ps1')}
    if (technology == 'source-windows-setup' and recipe_dirs
            and any(PurePosixPath(f).parent in recipe_dirs
                    and PurePosixPath(f).suffix.lower() == '.iss' for f in files)):
        roots.add('build-windows')
    if all(marker in files for marker in SOURCE_RELEASE_MARKERS):
        roots.discard(SOURCE_RELEASE_PACKAGE)
    return frozenset(roots)


def is_declared_output(name, roots):
    p = PurePosixPath(name)
    if (p.is_absolute() or '..' in p.parts or '\\' in name or not p.parts):
        return False
    return any(len(p.parts) > len(PurePosixPath(root).parts)
               and p.parts[:len(PurePosixPath(root).parts)] == PurePosixPath(root).parts
               for root in roots)


def check_new_outputs(source, actual, original, technology, *, generated_files=(), expected_artifact=None):
    """Verify new files only, never suppress changed/deleted original inputs."""
    source = Path(source)
    roots = declared_output_roots(original, technology)
    protected_release_package = all(marker in original for marker in SOURCE_RELEASE_MARKERS)
    explicit = set(generated_files)
    if expected_artifact:
        explicit.add(expected_artifact)
    # The source-manifest scanner intentionally skips build/cache folders.
    # Inspect their *locations* independently so an unexpected nested build
    # directory cannot hide changes just because its name is excluded.
    from local_source_prepare import EXCLUDED_NAMES
    output_names = set(OUTPUT_NAMES.get(technology, ())) | {PurePosixPath(r).name for r in roots}
    skip = EXCLUDED_NAMES - {name.casefold() for name in output_names}
    for directory, names, _ in os.walk(source, topdown=True, followlinks=False):
        parent = Path(directory)
        rel_parent = parent.relative_to(source)
        for folder in list(names):
            candidate = parent / folder
            name = (rel_parent / folder).as_posix()
            if candidate.is_symlink() or getattr(candidate, 'is_junction', lambda: False)():
                raise ValueError('Derleme ağacında bağlantılı dizine izin verilmiyor: ' + name)
            if protected_release_package and name == SOURCE_RELEASE_PACKAGE:
                # This is an original source input, never a writable output root.
                continue
            if folder.casefold() in output_names:
                # A top-level recognized output folder, or one belonging to a
                # recognized subproject, is permitted; other nesting is not.
                if name not in roots:
                    raise ValueError('Tanımsız derleme çıktı dizini: ' + name)
                # A generated output tree must not conceal reparse points or
                # symlinks just because it is omitted from the source scan.
                for out_parent, out_dirs, out_files in os.walk(candidate, followlinks=False):
                    for entry in (*out_dirs, *out_files):
                        item = Path(out_parent) / entry
                        if item.is_symlink() or getattr(item, 'is_junction', lambda: False)():
                            raise ValueError('Derleme çıktısında bağlantıya izin verilmiyor: '
                                             + item.relative_to(source).as_posix())
                names.remove(folder)
            elif folder.casefold() in skip:
                names.remove(folder)
    for name in sorted(set(actual) - set(original)):
        file = source / name
        if _path_has_link_component(file) or not file.is_file():
            raise ValueError('Derleme çıktısı güvenli normal dosya değil: ' + name)
        if name in explicit or is_declared_output(name, roots):
            continue
        raise ValueError('Test/derleme kaynakta beklenmeyen girdi oluşturdu: ' + name)
    return roots
