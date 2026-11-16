"""Read-only project technology detection; results never authorize a build."""
import json
import os
from pathlib import Path
import xml.etree.ElementTree as ET


IGNORED_DIRECTORIES = {
    '.git', '.venv', 'venv', 'node_modules', 'dist', 'build', 'target',
    'bin', 'obj', '__pycache__', '.next', '.test-tmp', '.pytest_cache', 'local-state', 'Jobs',
}
ELECTRON_BUILDER_CONFIGS = {
    'electron-builder.yml', 'electron-builder.yaml', 'electron-builder.json',
    'electron-builder.json5', 'electron-builder.js', 'electron-builder.cjs',
    'electron-builder.ts',
}
ELECTRON_FORGE_CONFIGS = {
    'forge.config.js', 'forge.config.cjs', 'forge.config.mjs', 'forge.config.ts',
}
BUILD_ENTRYPOINT_NAMES = {
    'Windows_Kurulum_Olustur.ps1', 'build-windows.ps1', 'build_windows.py',
}


def _project_files(root):
    for current, directories, filenames in os.walk(root, followlinks=False):
        current_path = Path(current)
        directories[:] = sorted(
            name for name in directories
            if name not in IGNORED_DIRECTORIES
            and not (current_path / name).is_symlink()
        )
        for filename in filenames:
            path = current_path / filename
            if not path.is_symlink():
                yield path


def _read_json(path, issues):
    try:
        value = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        issues.append(f'{path.name} okunamadı: {exc}')
        return None
    if not isinstance(value, dict):
        issues.append(f'{path.name} kök değeri nesne değil')
        return None
    return value


def _valid_xml(path, issues):
    try:
        return ET.parse(path).getroot().tag.rsplit('}', 1)[-1]
    except (OSError, ET.ParseError) as exc:
        issues.append(f'{path.name} geçerli XML değil: {exc}')
        return None


def _inspect_node_package(package_path, root, issues):
    package = _read_json(package_path, issues)
    if package is None:
        return set(), set()
    evidence = {package_path.relative_to(root).as_posix()}
    technologies = {'node'}
    engines = set()
    dependencies = {}
    for section in ('dependencies', 'devDependencies', 'optionalDependencies'):
        value = package.get(section, {})
        if isinstance(value, dict):
            dependencies.update(value)

    config_names = set()
    current = package_path.parent
    while current == root or root in current.parents:
        try:
            config_names.update(path.name for path in current.iterdir()
                                if path.is_file() and not path.is_symlink())
        except OSError:
            break
        if current == root:
            break
        current = current.parent

    has_builder = bool(ELECTRON_BUILDER_CONFIGS & config_names)
    has_forge = bool(ELECTRON_FORGE_CONFIGS & config_names)
    has_electron = ('electron' in dependencies or
                    any(name.startswith('@electron-forge/') for name in dependencies) or
                    has_builder or has_forge)
    if has_electron:
        technologies.add('electron')
        if 'electron-builder' in dependencies or has_builder:
            engines.add('electron-builder')
        if any(name.startswith('@electron-forge/') for name in dependencies) or has_forge:
            engines.add('electron-forge')
    if any(name in dependencies for name in ('next', 'react', 'vue', 'vite')):
        technologies.add('web')
    if not has_electron:
        engines.add('package-scripts')
    return technologies, engines


def detect_project(source):
    """Detect root-level project metadata without running project code or tools."""
    root = Path(source).expanduser()
    if not root.is_dir():
        raise ValueError('Teknoloji denetimi için proje klasörü gerekli')
    from project_roots import resolve_project_root
    root = resolve_project_root(root)

    issues = []
    evidence = set()
    technologies = set()
    root_technologies = set()
    engines = set()
    root_electron_app = False
    from electron_project import inspect_project as inspect_electron_project
    desktop = inspect_electron_project(root)
    if desktop:
        root_electron_app = True
        technologies.update({'electron', 'node'})
        root_technologies.update({'electron', 'node'})
        engines.add('electron-builder')
        evidence.add(desktop['config'])
    project_files = list(_project_files(root))
    package_settings = (root / 'packpilot-package.json' if (root / 'packpilot-package.json').is_file() else root / 'pilotage-package.json')
    if package_settings.is_file() and not package_settings.is_symlink():
        settings = _read_json(package_settings, issues)
        java = settings.get('java') if settings else None
        if isinstance(java, dict) and java.get('source_dir'):
            technologies.add('java')
            root_technologies.add('java')
            engines.add('JDK')
            evidence.add('pilotage-package.json')
    for package_path in project_files:
        if package_path.name == 'package.json':
            node_technologies, node_engines = _inspect_node_package(package_path, root, issues)
            technologies.update(node_technologies)
            engines.update(node_engines)
            if package_path.parent == root:
                root_technologies.update(node_technologies)
            if package_path.parent == root and 'electron' in node_technologies:
                root_electron_app = True
            if node_technologies:
                evidence.add(package_path.relative_to(root).as_posix())

        if package_path.name == 'manifest.json':
            manifest = _read_json(package_path, issues)
            if manifest is not None:
                evidence.add(package_path.relative_to(root).as_posix())
                if manifest.get('manifest_version') in (2, 3):
                    technologies.add('browser-extension')
                    engines.add('extension-manifest')
                    if package_path.parent == root:
                        root_technologies.add('browser-extension')

    root_markers = (
        ('pyproject.toml', 'python'), ('setup.py', 'python'),
        ('requirements.txt', 'python'),
    )
    for filename, technology in root_markers:
        path = root / filename
        if path.is_file() and not path.is_symlink():
            technologies.add(technology)
            root_technologies.add(technology)
            evidence.add(filename)
    for path in root.glob('*.spec'):
        if path.is_file() and not path.is_symlink():
            technologies.add('python')
            root_technologies.add('python')
            evidence.add(path.name)
            engines.add('PyInstaller')

    # Toolchain manifests take precedence over application catalog identities.
    for filename, technology, engine in (
        ('Cargo.toml', 'rust', 'Cargo'),
        ('go.mod', 'go', 'Go'),
        ('pubspec.yaml', 'flutter', 'Flutter'),
    ):
        marker = root / filename
        if marker.is_file() and not marker.is_symlink():
            technologies.add(technology)
            root_technologies.add(technology)
            evidence.add(filename)
            engines.add(engine)

    if (root / 'CMakeLists.txt').is_file() and not (root / 'CMakeLists.txt').is_symlink():
        technologies.add('cpp')
        root_technologies.add('cpp')
        evidence.add('CMakeLists.txt')
        engines.add('CMake')

    for path in project_files:
        if path.suffix.lower() == '.csproj':
            if _valid_xml(path, issues) == 'Project':
                technologies.add('dotnet')
                if path.parent == root:
                    root_technologies.add('dotnet')
                evidence.add(path.relative_to(root).as_posix())
        elif path.name == 'pom.xml':
            if _valid_xml(path, issues) == 'project':
                technologies.add('java')
                if path.parent == root:
                    root_technologies.add('java')
                evidence.add(path.relative_to(root).as_posix())
                engines.add('Maven')
        elif path.name in ('build.gradle', 'build.gradle.kts'):
            technologies.add('java')
            if path.parent == root:
                root_technologies.add('java')
            evidence.add(path.relative_to(root).as_posix())
            engines.add('Gradle')

    if 'python' in technologies and 'PyInstaller' not in engines:
        engines.add('profile-defined')
    if 'node' in root_technologies and not root_electron_app:
        engines.add('package-scripts')

    build_entrypoints = sorted(
        path.relative_to(root).as_posix() for path in project_files
        if path.name in BUILD_ENTRYPOINT_NAMES
    )
    installer_recipes = sorted(
        path.relative_to(root).as_posix() for path in project_files
        if path.suffix.lower() == '.iss'
    )
    if installer_recipes:
        engines.add('Inno Setup')

    primary = None
    primary_technologies = root_technologies or technologies
    core_technologies = primary_technologies - {'node'}
    if 'browser-extension' in core_technologies and core_technologies <= {'browser-extension', 'web'}:
        primary = 'browser-extension'
    elif root_electron_app and 'electron' in core_technologies and core_technologies <= {'electron', 'web'}:
        primary = 'electron'
    elif 'electron' in core_technologies and 'web' in core_technologies:
        primary = 'multiple'
    elif 'electron' in core_technologies and core_technologies == {'electron'}:
        primary = 'electron'
    elif len(core_technologies) == 1:
        primary = next(iter(core_technologies))
    elif len(core_technologies) > 1:
        primary = 'multiple'
    elif 'node' in primary_technologies:
        primary = 'node'

    return {
        'primary': primary or 'unknown',
        'technologies': sorted(technologies),
        'root_technologies': sorted(root_technologies),
        'additional_technologies': sorted(technologies - root_technologies),
        'engine_candidates': sorted(engines),
        'build_entrypoints': build_entrypoints,
        'installer_recipes': installer_recipes,
        'evidence': sorted(evidence),
        'issues': issues,
        'build_verified': False,
        'project_root': str(root),
        'desktop_recipe': desktop['config'] if desktop else None,
    }
