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
    from path_safety import reject_reparse_path
    reject_reparse_path(root)
    for current, directories, filenames in os.walk(root, followlinks=False):
        current_path = Path(current)
        directories[:] = sorted(
            name for name in directories
            if name not in IGNORED_DIRECTORIES
            and not _path_is_reparse(current_path / name)
        )
        for filename in filenames:
            path = current_path / filename
            if not _path_is_reparse(path):
                yield path


def _path_is_reparse(path):
    from path_safety import has_reparse_or_link
    try:
        return has_reparse_or_link(path)
    except OSError:
        return True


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
    from path_safety import reject_reparse_path
    reject_reparse_path(root)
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
    elif (root / 'meson.build').is_file() and not (root / 'meson.build').is_symlink():
        technologies.add('cpp')
        root_technologies.add('cpp')
        evidence.add('meson.build')
        engines.add('Meson')
    elif any(p.is_file() and not p.is_symlink() for p in (*root.glob('*.sln'), *root.glob('*.vcxproj'))):
        root_vcxproj = [p for p in sorted(root.glob('*.vcxproj')) if p.is_file() and not p.is_symlink()]
        root_slns = [p for p in sorted(root.glob('*.sln')) if p.is_file() and not p.is_symlink()]
        dotnet_sln = None
        cpp_sln = None
        for sln in root_slns:
            if sln.stat().st_size <= 256 * 1024:
                stext = sln.read_text(encoding='utf-8-sig', errors='ignore').casefold()
                if any(ext in stext for ext in ('.csproj', '.fsproj', '.vbproj')) and '.vcxproj' not in stext:
                    dotnet_sln = dotnet_sln or sln
                else:
                    cpp_sln = cpp_sln or sln
        if dotnet_sln is not None and not root_vcxproj:
            technologies.add('dotnet')
            root_technologies.add('dotnet')
            evidence.add(dotnet_sln.name)
            engines.add('.NET')
        if root_vcxproj or cpp_sln is not None:
            technologies.add('cpp')
            root_technologies.add('cpp')
            marker = root_vcxproj[0] if root_vcxproj else cpp_sln
            evidence.add(marker.name)
            engines.add('MSBuild')
    elif (root / 'build.ninja').is_file() and not (root / 'build.ninja').is_symlink():
        technologies.add('cpp')
        root_technologies.add('cpp')
        evidence.add('build.ninja')
        engines.add('Ninja')
    elif any(p.is_file() and not p.is_symlink() for p in root.glob('*.pro')):
        technologies.add('cpp')
        root_technologies.add('cpp')
        marker = next(p for p in sorted(root.glob('*.pro')) if p.is_file() and not p.is_symlink())
        evidence.add(marker.name)
        engines.add('qmake')

    for path in project_files:
        if path.suffix.lower() in {'.csproj', '.fsproj', '.vbproj'}:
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

    from rust_windows_adapter import is_tauri, _rust_settings
    from rust_source_context import choose_manifest, TAURI_NAMES
    rust_inventory = {p.relative_to(root).as_posix() for p in project_files
                      if p.name == 'Cargo.toml' or p.name in TAURI_NAMES}
    rust_manifest = None
    rust_explicit = False
    if any(p.endswith('Cargo.toml') for p in rust_inventory):
        try:
            rust_settings = _rust_settings(root)
            rust_explicit = rust_settings.get('manifest') is not None
            rust_manifest = choose_manifest(rust_inventory, rust_settings)
        except (ValueError, OSError) as exc:
            issues.append(str(exc))
    tauri_desktop = bool(rust_manifest and is_tauri(root))
    if tauri_desktop:
        technologies.add('rust')
        root_technologies.add('rust')
        engines.update({'Cargo', 'Tauri'})
        evidence.add('src-tauri/Cargo.toml' if (root / 'src-tauri/Cargo.toml').is_file() else rust_manifest)
    elif rust_explicit and rust_manifest:
        technologies.add('rust')
        root_technologies.add('rust')
        engines.add('Cargo')
        evidence.add(rust_manifest)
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
    from rust_special_adapter import try_detect
    special_rust = try_detect(root) if rust_manifest else None
    from rust_electron_adapter import try_selected as hybrid_rust_electron
    if hybrid_rust_electron(root) and 'electron' in core_technologies and core_technologies <= {'rust', 'electron', 'web'}:
        primary = 'electron'
        engines.add('Rust + Electron')
    elif rust_explicit and rust_manifest and not root_electron_app:
        primary = 'rust'
    elif special_rust and not root_electron_app and core_technologies <= {'rust', 'python', 'web'}:
        primary = 'rust'
        engines.add(special_rust)
    elif tauri_desktop and not root_electron_app and core_technologies <= {'rust', 'web'}:
        primary = 'rust'
    elif 'browser-extension' in core_technologies and core_technologies <= {'browser-extension', 'web'}:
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

    if primary is None:
        from packpilot_core.adapters.other_languages import plan_other_language
        other_plan = plan_other_language(root)
        if other_plan.get('language') == 'multiple':
            primary = 'multiple'
            technologies.update(other_plan.get('candidates', ()))
            root_technologies.update(other_plan.get('candidates', ()))
        elif other_plan.get('language'):
            lang = other_plan['language']
            primary = lang
            technologies.add(lang)
            root_technologies.add(lang)
            engines.add(other_plan['display_name'])
            if other_plan.get('evidence'):
                evidence.add(other_plan['evidence'])
        else:
            from packpilot_core.adapters.platform_and_game import inspect_platform_target
            plat = inspect_platform_target(root)
            game_targets = [t for t in plat.get('targets', ()) if t['family'] == 'games']
            if len(game_targets) == 1:
                gt = game_targets[0]
                primary = gt['target_id']
                technologies.add(primary)
                root_technologies.add(primary)
                engines.add(gt['display_name'])
                evidence.add(gt['evidence'])
            elif len(game_targets) > 1:
                primary = 'multiple'
                for gt in game_targets:
                    technologies.add(gt['target_id'])
                    root_technologies.add(gt['target_id'])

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
