"""Bounded, read-only cross-technology source facts (groups 2–12).

This is a discovery catalogue, NOT a trusted build plan. No source script is
executed; all claims are tagged with the evidence that established them.
Callers supply a validated tree and a size-limited manifest reader.
"""
from __future__ import annotations

from collections import defaultdict
import configparser
from pathlib import PurePosixPath
import re

MAX_FILES = 20_000
MAX_TEXT = 128 * 1024
MAX_ITEMS = 120

# Names are declarative signals, not permission to invoke these tools.
TECHNOLOGIES = {
    'Python': ('pyproject.toml', 'requirements.txt', 'requirements-dev.txt', 'setup.cfg', 'setup.py', 'Pipfile', 'Pipfile.lock', 'poetry.lock', 'uv.lock', 'pdm.lock', 'pixi.toml', 'environment.yml', 'environment.yaml', 'conda-lock.yml', 'hatch.toml'),
    'Node.js': ('package.json', 'package-lock.json', 'pnpm-lock.yaml', 'yarn.lock', 'bun.lockb', 'bun.lock'),
    'Rust': ('Cargo.toml', 'Cargo.lock', 'src-tauri/tauri.conf.json', 'tauri.conf.json'),
    '.NET': ('global.json', 'Directory.Build.props', 'Directory.Packages.props'),
    'Go': ('go.mod', 'go.sum'),
    'Java / JVM': ('pom.xml', 'build.gradle', 'build.gradle.kts', 'settings.gradle', 'settings.gradle.kts'),
    'Flutter / Dart': ('pubspec.yaml', 'pubspec.lock'),
    'Ruby': ('Gemfile', 'Gemfile.lock', 'Rakefile'),
    'PHP': ('composer.json', 'composer.lock'),
    'Elixir': ('mix.exs', 'mix.lock'),
    'Zig': ('build.zig', 'build.zig.zon'),
    'C / C++': ('CMakeLists.txt', 'meson.build', 'Makefile', 'configure.ac'),
    'Swift': ('Package.swift', 'Podfile'),
    'Unity': ('ProjectSettings/ProjectVersion.txt',),
    'Godot': ('project.godot',),
    'Unreal': ('UnrealBuildTool.cs',),
    'Android': ('AndroidManifest.xml', 'gradle.properties'),
    'iOS / Apple': ('Info.plist',),
}
SUFFIX_TECH = {'.csproj': '.NET', '.fsproj': '.NET', '.vbproj': '.NET', '.sln': '.NET',
                '.xcodeproj': 'Xcode', '.xcworkspace': 'Xcode', '.uproject': 'Unreal',
                '.gemspec': 'Ruby', '.slnx': '.NET', '.vcxproj': 'C / C++',
                '.dproj': 'Delphi', '.lpi': 'Lazarus', '.nimble': 'Nim'}
BUILD = {'pyinstaller': ('.spec',), 'Nuitka': ('nuitka-project.yml', 'nuitka-project.yaml'),
         'Briefcase': ('briefcase.toml',), 'cx_Freeze': ('cxfreeze.toml',), 'Inno Setup': ('.iss',), 'NSIS': ('.nsi', '.nsh'),
         'WiX': ('.wxs',), 'MSBuild': ('.csproj', '.fsproj', '.vbproj', '.vcxproj'),
         'CMake': ('CMakeLists.txt',), 'Tauri': ('tauri.conf.json',),
         'Electron Builder': ('electron-builder.json', 'electron-builder.yml', 'electron-builder.yaml'),
         'Docker': ('Dockerfile',), 'GitHub Actions': ('.github/workflows/',),
         'Gradle': ('build.gradle', 'build.gradle.kts'), 'Maven': ('pom.xml',),
         'Cargo': ('Cargo.toml',), 'Go': ('go.mod',), 'Flutter': ('pubspec.yaml',)}
TEST = {'pytest': ('pytest.ini', 'conftest.py', 'tox.ini'), 'tox': ('tox.ini',),
        'nox': ('noxfile.py',), 'Hypothesis': ('hypothesis.ini',), 'Coverage.py': ('.coveragerc',),
        'Ruff': ('ruff.toml', '.ruff.toml'), 'mypy': ('mypy.ini',), 'Pyright': ('pyrightconfig.json',), 'Jest': ('jest.config.js', 'jest.config.ts'),
        'Vitest': ('vitest.config.ts', 'vitest.config.js'), 'Playwright': ('playwright.config.ts',),
        'Cargo test': ('Cargo.toml',), 'Maven test': ('pom.xml',), 'Gradle test': ('build.gradle', 'build.gradle.kts'),
        'dotnet test': ('.sln', '.slnx'), 'Go test': ('go.mod',)}
INSTALLERS = {'Inno Setup': ('.iss',), 'NSIS': ('.nsi',), 'WiX': ('.wxs',),
              'MSIX': ('.appxmanifest',), 'Debian': ('debian/control',),
              'Flatpak': ('.flatpak.json', '.flatpak.yml'), 'Snap': ('snapcraft.yaml',),
              'RPM': ('.spec.in',)}
ICONS = ('.ico', '.png', '.svg', '.icns', '.webp', '.jpg', '.jpeg')
RELEASE_FILES = {'RELEASE-INFO.json', 'release-config.json', 'windows-build.json',
                 'packpilot-package.json', 'pilotage-package.json'}


def catalogue(paths, read):
    """Return evidence for all 11 additional discovery groups.

    No file is read unless it is a recognized configuration manifest; unrelated
    arbitrary project contents are never requested from the read callback.
    """
    if not isinstance(paths, (list, tuple, set, frozenset, dict)) or len(paths) > MAX_FILES:
        raise ValueError('Invalid or oversized source inventory')
    files = set()
    for raw in paths:
        if not isinstance(raw, str) or not raw or '\\' in raw or '\x00' in raw or ':' in raw:
            continue
        p = PurePosixPath(raw)
        if p.is_absolute() or '..' in p.parts or str(p) != raw:
            continue
        files.add(raw)
    by_name = defaultdict(list)
    for path in sorted(files):
        by_name[PurePosixPath(path).name.casefold()].append(path)
    evidence = defaultdict(list)
    seen = set()
    from source_components import discover_components
    owner_roots = {PurePosixPath(path) for path in discover_components(files)}

    def add(group, key, value, source, rule, confidence='detected'):
        if value is None or value == '' or len(evidence[group]) >= MAX_ITEMS:
            return
        val = str(value)[:256]
        token = (group, key, val, source)
        if token in seen:
            return
        seen.add(token)
        source_path = PurePosixPath(str(source).split('#', 1)[0])
        owner = next((parent.as_posix() for parent in source_path.parents if parent in owner_roots), '.')
        evidence[group].append({'field': key, 'value': val, 'source': source,
                                'rule': rule, 'confidence': confidence,
                                'component': owner})

    def match_file(name):
        return [p for p in files if PurePosixPath(p).name.casefold() == name.casefold()]

    def get(path):
        if path not in files:
            return None
        try:
            value = read(path)
        except (OSError, ValueError, TypeError, KeyError, UnicodeError):
            return None
        if isinstance(value, str):
            return value if len(value) <= MAX_TEXT else None
        if isinstance(value, dict):
            return value
        return None

    # Lightweight dispatch: inventory names are checked once, before any deep
    # technology-specific reader receives the source read callback.
    from source_intelligence_router import detect_families
    routes = detect_families(files)
    active = set(routes)
    manifest = get('manifest.json')
    if isinstance(manifest, dict) and manifest.get('manifest_version') in (2, 3):
        active.add('extensions')
        routes.setdefault('extensions', ['manifest.json'])
    elif (isinstance(manifest, dict) and isinstance(manifest.get('start_url'), str)
          and isinstance(manifest.get('name') or manifest.get('short_name'), str)):
        active.add('web')
        routes.setdefault('web', ['manifest.json'])
    from source_intelligence_family_contracts import inspect_family_contracts
    inspect_family_contracts(files, active, add)
    from source_intelligence_structured_contracts import inspect_structured_contracts
    inspect_structured_contracts(files, active, get, add)
    if 'web' in active:
        from source_intelligence_pwa import inspect_pwa
        inspect_pwa(files, get, add)
    if 'extensions' in active:
        from source_intelligence_extensions import inspect_extensions
        inspect_extensions(files, get, add)
    if 'mobile' in active:
        from source_intelligence_mobile import inspect_mobile
        inspect_mobile(files, get, add)
    if 'other' in active:
        from source_intelligence_other import inspect_other
        inspect_other(files, get, add)
    if 'games' in active:
        from source_intelligence_games import inspect_games
        inspect_games(files, get, add)
    if 'flutter' in active:
        from source_intelligence_flutter import inspect_flutter
        inspect_flutter(files, get, add)
    if 'apple' in active:
        from source_intelligence_apple import inspect_apple
        inspect_apple(files, get, add)

    # 2. Icons: low-confidence file suggestions, high-confidence explicit config.
    for path in sorted(files):
        if path.lower().endswith(ICONS) and ('icon' in path.lower() or 'logo' in path.lower()
                                           or path.lower().endswith('.ico')):
            add('visuals', 'candidate', path, path, 'asset-filename', 'candidate')
    # .NET / MSBuild family: bounded XML, no property expansion or imports.
    from source_intelligence_dotnet import inspect_dotnet
    if 'dotnet' in active:
        inspect_dotnet(files, get, add)

    # C/C++ family: bounded declarative evidence, no CMake/Make/MSBuild execution.
    from source_intelligence_cpp import inspect_cpp
    if 'cpp' in active:
        inspect_cpp(files, get, add)

    # Rust/Cargo/Tauri family: bounded TOML and JSON evidence, no script execution.
    from source_intelligence_rust import inspect_rust
    if 'rust' in active:
        inspect_rust(files, get, add)

    # Java/Kotlin/JVM: bounded Maven/Gradle declarations, no script evaluation.
    if 'jvm' in active:
        from source_intelligence_jvm import inspect_jvm
        inspect_jvm(files, get, add)

    # Go / Wails / Fyne family: bounded declarations only.
    if 'go' in active:
        from source_intelligence_go import inspect_go
        inspect_go(files, get, add)

    # JavaScript/TypeScript family: read every bounded, declared workspace package.
    # The detector adds evidence only; it never executes package scripts.
    if 'javascript' in active:
        from source_intelligence_javascript import inspect_javascript
        inspect_javascript(files, get, add)
        from source_intelligence_js_contracts import inspect_js_contracts
        inspect_js_contracts(files, get, add)
    if active.intersection(('python', 'javascript')):
        from source_intelligence_project_contracts import inspect_project_contracts
        inspect_project_contracts(files, get, add)

    def inspect_python_family():
        from source_intelligence_scopes import safe_python_requirement
        py = get('pyproject.toml')
        if isinstance(py, dict):
            project = py.get('project') if isinstance(py.get('project'), dict) else {}
            for dep in project.get('dependencies', []) if isinstance(project.get('dependencies'), list) else []:
                if safe_python_requirement(dep):
                    add('dependencies', 'python', dep, 'pyproject.toml', 'project.dependencies', 'declared')
            build = py.get('build-system') if isinstance(py.get('build-system'), dict) else {}
            if isinstance(build.get('build-backend'), str):
                add('build', 'backend', build['build-backend'], 'pyproject.toml', 'build-system', 'declared')
        # Python family: separate declarative evidence from commands in arbitrary scripts.
        # Never execute setup.py, .spec, noxfile.py or README examples.
        def python_manifest(path):
            doc = get(path)
            if isinstance(doc, dict):
                return doc
            if not isinstance(doc, str):
                return {}
            if path.lower().endswith(('.toml', '.lock')) and path.lower() not in ('pipfile.lock',):
                try:
                    import tomllib
                    return tomllib.loads(doc)
                except (ValueError, TypeError):
                    return {}
            if path.lower().endswith(('.ini', '.cfg')):
                parser = configparser.ConfigParser(interpolation=None, strict=True)
                try:
                    parser.read_string(doc)
                    return {section: dict(parser.items(section)) for section in parser.sections()}
                except configparser.Error:
                    return {}
            return {}

        python_names = {'pyproject.toml', 'setup.cfg', 'Pipfile', 'tox.ini',
                        'pytest.ini', 'briefcase.toml', 'cxfreeze.toml',
                        'ruff.toml', '.ruff.toml', 'mypy.ini'}
        for path in sorted(files):
            filename = PurePosixPath(path).name
            if filename not in python_names and not re.fullmatch(r'requirements(?:[-_][\w.-]+)?\.txt', filename, re.I):
                continue
            doc = python_manifest(path) if filename in python_names else get(path)
            if isinstance(doc, dict):
                # Well-known PEP 621, Poetry, PDM, Hatch, Briefcase and setup.cfg declarations.
                tool = doc.get('tool') if isinstance(doc.get('tool'), dict) else {}
                if filename == 'pyproject.toml':
                    project = doc.get('project')
                    requirements = project.get('dependencies') if isinstance(project, dict) else None
                    if isinstance(requirements, list):
                        for dependency in requirements[:MAX_ITEMS]:
                            if safe_python_requirement(dependency):
                                add('dependencies', 'python', dependency, path, 'project.dependencies', 'declared')
                for backend in ('poetry', 'pdm', 'hatch', 'briefcase', 'uv', 'rye'):
                    if backend in tool or (backend == 'briefcase' and filename == 'briefcase.toml'):
                        add('architecture', 'python_tool', backend, path, 'python-tool-section', 'declared')
                build_system = doc.get('build-system')
                if isinstance(build_system, dict):
                    backend = build_system.get('build-backend')
                    if isinstance(backend, str):
                        add('build', 'backend', backend, path, 'pep517-build-backend', 'declared')
                if filename == 'setup.cfg':
                    options = doc.get('options', {})
                    if isinstance(options, dict):
                        for line in str(options.get('install_requires', '')).splitlines()[:MAX_ITEMS]:
                            item = line.strip()
                            if safe_python_requirement(item):
                                add('dependencies', 'python', item, path, 'setuptools.install_requires', 'declared')
                    metadata = doc.get('metadata', {})
                    if isinstance(metadata, dict):
                        for key in ('name', 'version', 'author', 'license'):
                            if isinstance(metadata.get(key), str):
                                add('architecture', 'declared_' + key, metadata[key], path, 'setuptools.metadata', 'declared')
                if filename == 'Pipfile':
                    for section in ('packages', 'dev-packages'):
                        entries = doc.get(section)
                        if isinstance(entries, dict):
                            for name in list(entries)[:MAX_ITEMS]:
                                add('dependencies', section, name, path, 'pipenv.' + section, 'declared')
                if filename == 'tox.ini' and isinstance(doc.get('tox'), dict):
                    envs = doc['tox'].get('envlist')
                    if envs:
                        add('quality', 'test_environments', envs, path, 'tox.envlist', 'declared')
            if isinstance(doc, str) and filename.lower().startswith('requirements'):
                for line in doc.splitlines()[:MAX_ITEMS]:
                    entry = line.split('#', 1)[0].strip()
                    # Do not expand arbitrary includes, VCS URLs or local paths.
                    if re.match(r'^[A-Za-z0-9][A-Za-z0-9_.-]*(?:\s*(?:[<>=!~]=?|\[))', entry) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', entry):
                        add('dependencies', 'python', entry, path, 'requirements-declaration', 'declared')
            if filename == 'pyproject.toml' and isinstance(doc, dict):
                proj = doc.get('project') if isinstance(doc.get('project'), dict) else {}
                optional = proj.get('optional-dependencies')
                if isinstance(optional, dict):
                    for extra, deps in optional.items():
                        if isinstance(extra, str) and isinstance(deps, list):
                            for dep in deps[:MAX_ITEMS]:
                                if safe_python_requirement(dep):
                                    add('dependencies', 'python_extra_' + extra, dep, path, 'pep621-optional', 'declared')
                for section in ('pytest', 'ruff', 'mypy', 'black', 'coverage', 'pyright', 'nuitka'):
                    if section in (doc.get('tool') or {}) and isinstance(doc.get('tool'), dict):
                        add('quality' if section != 'nuitka' else 'build', 'python_tool', section,
                            path, 'pyproject.tool', 'declared')
        # Buildozer is a Kivy-specific mobile packaging declaration. Its
        # presence is a candidate signal, not evidence the app can be built.
        for path in sorted(files):
            if PurePosixPath(path).name.lower() == 'buildozer.spec':
                add('architecture', 'framework', 'Kivy', path,
                    'kivy.buildozer.discovery', 'candidate')
        # Read-only framework/build fingerprints derived from declared dependencies.
        python_frameworks = {'pyside6': 'PySide6 / Qt', 'pyqt6': 'PyQt6 / Qt',
                             'pyqt5': 'PyQt5 / Qt', 'tkinter': 'Tkinter',
                             'customtkinter': 'CustomTkinter', 'kivy': 'Kivy',
                             'flet': 'Flet', 'wxpython': 'wxPython',
                             'fastapi': 'FastAPI', 'django': 'Django',
                             'flask': 'Flask', 'streamlit': 'Streamlit',
                             'pyinstaller': 'PyInstaller', 'nuitka': 'Nuitka',
                             'cx-freeze': 'cx_Freeze', 'briefcase': 'Briefcase'}
        for item in list(evidence['dependencies']):
            if not (item['field'] == 'python' or item['field'].startswith('python_extra_')
                    or item['field'] in ('packages', 'dev-packages')):
                continue
            match = re.match(r'^([\w.-]+)', item['value'])
            if match:
                framework = python_frameworks.get(match.group(1).lower().replace('_', '-'))
                if framework:
                    add('architecture', 'framework', framework, item['source'],
                        'python-declared-dependency', 'declared')
        for path in sorted(files):
            filename = PurePosixPath(path).name.lower()
            if filename in ('setup.py', 'noxfile.py') or path.lower().endswith('.spec'):
                add('structure', 'python_script_declared', path, path,
                    'python-script-name', 'candidate')
            if filename in ('pyinstaller.spec',) or filename.endswith('.spec'):
                add('build', 'recipe_candidate', path, path, 'pyinstaller-spec-file', 'candidate')
        cargo = get('Cargo.toml')
        if isinstance(cargo, dict):
            deps = cargo.get('dependencies') if isinstance(cargo.get('dependencies'), dict) else {}
            for name in list(deps)[:MAX_ITEMS]:
                add('dependencies', 'rust', name, 'Cargo.toml', 'dependencies', 'declared')


    if 'python' in active:
        from source_intelligence_python_contracts import inspect_python_contracts
        inspect_python_contracts(files, get, add)
        inspect_python_family()
        from source_intelligence_python_gui import inspect_python_gui
        if any(row.get('field') == 'framework' and '/ Qt' in str(row.get('value', ''))
               for row in evidence['architecture']):
            inspect_python_gui(files, get, add)
            from source_intelligence_python_gui import inspect_qt_qml_qmake
            inspect_qt_qml_qmake(files, get, add)
        elif any(item.get('field') == 'framework' and item.get('value') == 'PyInstaller'
                 for item in evidence['architecture']):
            # A declared PyInstaller dependency needs the spec reader even
            # without Qt. Never scan unrelated Kivy/custom .spec files.
            inspect_python_gui(files, get, add, scan_qt=False)
        from source_intelligence_python_packaging import inspect_python_packaging
        inspect_python_packaging(files, get, add)
        # Tkinter is a Python stdlib module, typically absent from dependency
        # manifests. Probe only bounded entry scripts in an identified Python
        # project, then dispatch the same deep reader used for declared GUI deps.
        from source_intelligence_python_desktop import (inspect_python_desktop,
                                                        detect_python_entry_frameworks)
        detect_python_entry_frameworks(files, get, add)
        declared_gui = set()
        for observation in evidence['architecture']:
            if observation.get('field') == 'framework':
                framework = observation.get('value')
                declared_gui.update({'tkinter'} if framework == 'Tkinter' else
                                    {'customtkinter'} if framework == 'CustomTkinter' else
                                    {'kivy'} if framework == 'Kivy' else
                                    {'flet'} if framework == 'Flet' else
                                    {'wxpython'} if framework == 'wxPython' else set())
        inspect_python_desktop(files, get, add, declared_gui)
        # Web-specific readers are invoked only for declared Python web stacks.
        from source_intelligence_python_web import inspect_python_web
        declared_web = set()
        for observation in evidence['architecture']:
            if observation.get('field') == 'framework':
                val = observation.get('value')
                # Web AST deep scans require manifest-declared dependencies.
                # A syntactic import alone is merely a candidate: do not
                # inspect an otherwise unrelated project's runtime code.
                if (val in ('FastAPI', 'Django', 'Flask', 'Streamlit') and
                        observation.get('confidence') == 'declared'):
                    declared_web.add(val.lower())
        inspect_python_web(files, get, add, declared_web)
        from source_intelligence_python_ecosystem import inspect_python_ecosystem
        inspect_python_ecosystem(files, get, add, declared_gui | declared_web)
        from source_intelligence_python_distribution import inspect_python_distribution
        inspect_python_distribution(files, get, add)
        from source_intelligence_python_artifacts import inspect_python_artifacts
        inspect_python_artifacts(files, get, add)

    # 3–8: filename-based signals include multi-module project layouts.
    for tech, signals in TECHNOLOGIES.items():
        for signal in signals:
            for path in sorted(files):
                if path == signal or path.endswith('/' + signal):
                    add('architecture', 'technology', tech, path, 'manifest-name')
    for path in sorted(files):
        name = PurePosixPath(path).name
        for suffix, tech in SUFFIX_TECH.items():
            if path.lower().endswith(suffix):
                add('architecture', 'technology', tech, path, 'file-extension')
        if name in ('Dockerfile', 'docker-compose.yml', 'compose.yaml'):
            add('structure', 'container', path, path, 'container-manifest')
        if name in ('pnpm-workspace.yaml', 'lerna.json', 'nx.json', 'turbo.json', 'rush.json'):
            add('structure', 'workspace', path, path, 'workspace-manifest')
        if path.startswith('.github/workflows/') and path.endswith(('.yml', '.yaml')):
            add('structure', 'ci_workflow', path, path, 'github-workflow')
        if '/' in path and name in ('package.json', 'pyproject.toml', 'Cargo.toml', 'go.mod', 'pom.xml'):
            add('structure', 'nested_project', path.rsplit('/', 1)[0], path, 'nested-manifest')
    for group, table in (('build', BUILD), ('quality', TEST), ('installer', INSTALLERS)):
        for kind, indicators in table.items():
            for path in sorted(files):
                if any(path.endswith(ind) for ind in indicators):
                    add(group, 'system', kind, path, 'project-declaration')

    # 9. Security: only explicit metadata / configuration is treated as evidence.
    for path in sorted(files):
        if path in ('SECURITY.md', '.github/SECURITY.md'):
            add('security', 'policy', path, path, 'security-policy')
        if path.endswith(('.sig', '.sha256', '.sha512')):
            add('security', 'signature_or_hash_file', path, path, 'filename', 'candidate')
        if PurePosixPath(path).name in ('CODEOWNERS', '.gitignore', '.gitleaks.toml', '.trivyignore'):
            add('security', 'configuration', path, path, 'filename')
    # 10. Source and 11. release/update; no credentials or network access.
    for path in sorted(files):
        if path in ('.gitmodules', '.git/config'):
            add('source', 'git_metadata', path, path, 'file-exists')
        if path in RELEASE_FILES or path.endswith(('latest.json', 'update-manifest.json')):
            add('release', 'manifest', path, path, 'file-exists')
    win = get('windows-build.json')
    if isinstance(win, dict) and isinstance(win.get('executable'), str):
        exe = win['executable']
        if (exe.lower().endswith('.exe') and '/' not in exe and '\\' not in exe and
                '..' not in exe and ':' not in exe and exe not in ('.exe',)):
            add('build', 'expected_executable', exe, 'windows-build.json', 'executable', 'declared')

    # 12. Rule provenance / coverage; immutable observations, not learned code.
    groups = ('identity', 'visuals', 'architecture', 'structure', 'dependencies', 'quality',
              'build', 'installer', 'security', 'source', 'release')
    observations = {g: evidence.get(g, []) for g in groups}
    from source_intelligence_python_coverage import assess_python_subtechnologies
    python_coverage = (assess_python_subtechnologies(files, observations, identity_evidence=observations.get('identity', ()))
                       if 'python' in active else None)
    javascript_coverage = None
    if 'javascript' in active:
        from source_intelligence_javascript_coverage import assess_javascript
        javascript_coverage = assess_javascript(observations, paths=files)
    from source_intelligence_family_coverage import assess_families
    return {'schema': 1, 'groups': observations,
            'family_coverage': assess_families(observations, active),
            'python_subtechnology_coverage': python_coverage,
            'javascript_subtechnology_coverage': javascript_coverage,
            'rules': sorted({item['rule'] for items in observations.values() for item in items}),
            'coverage': {g: bool(observations[g]) for g in groups},
            'inventory_file_count': len(files),
            'routing': {'detected_families': sorted(routes), 'evidence': routes,
                        'deep_readers_invoked': sorted(active),
                        'strategy': 'manifest-name-dispatch-v1'},
            'execution_authorized': False,
            'publish_authorized': False}
