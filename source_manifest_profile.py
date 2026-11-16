"""Bounded, read-only source declarations for all currently supported engines.

Identical path/reader inputs yield identical candidate metadata for local folders,
ZIP source and GitHub trees. Candidates are NEVER authorization to run commands.
"""
import ast
from pathlib import PurePosixPath
import re
import xml.etree.ElementTree as ET


def _s(value):
    return value.strip()[:256] if isinstance(value, str) else ''


def _path(value, files):
    value = _s(value)
    if not value or '\\' in value or ':' in value or '\x00' in value:
        return ''
    p = PurePosixPath(value)
    if p.is_absolute() or '..' in p.parts or str(p) not in files:
        return ''
    return str(p)


def _object(read, name, files):
    if name not in files:
        return {}
    try:
        obj = read(name)
    except (OSError, ValueError, TypeError, KeyError, UnicodeError, ET.ParseError):
        return {}
    return obj if isinstance(obj, dict) else {}


def _xml(read, name, files):
    if name not in files:
        return None
    try:
        value = read(name)
        if not isinstance(value, str) or len(value) > 128 * 1024 or '<!DOCTYPE' in value.upper():
            return None
        return ET.fromstring(value)
    except (OSError, ValueError, TypeError, KeyError, UnicodeError, ET.ParseError):
        return None


def _tag(root, tag):
    if root is None:
        return ''
    for elem in root.iter():
        if elem.tag.rsplit('}', 1)[-1] == tag and elem.text:
            return _s(elem.text)
    return ''


def _unique_file(files, predicate):
    matched = sorted(name for name in files if predicate(name))
    return matched[0] if len(matched) == 1 else ''


def _text(read, name):
    try:
        value = read(name)
    except (OSError, ValueError, KeyError, TypeError):
        return ''
    return value if isinstance(value, str) and len(value) <= 128 * 1024 else ''


def _composite_profile(files, read):
    release = _object(read, 'RELEASE-INFO.json', files)
    product = _s(release.get('product'))
    installer = release.get('installer')
    components = release.get('components')
    if not product or not isinstance(installer, dict) or not isinstance(components, dict):
        return {}
    spec = _unique_file(files, lambda p: PurePosixPath(p).name.casefold() == (product + '.spec').casefold())
    recipe = _unique_file(files, lambda p: PurePosixPath(p).name.casefold() == 'build-windows.ps1')
    setup = _unique_file(files, lambda p: p.lower().endswith('.iss'))
    if not spec or not recipe or not setup or len(components) < 2:
        return {}
    entry = ''
    try:
        tree = ast.parse(_text(read, spec))
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)
                 and isinstance(n.func, ast.Name) and n.func.id == 'Analysis' and n.args]
        if len(calls) == 1:
            scripts = calls[0].args[0]
            if isinstance(scripts, ast.List) and len(scripts.elts) == 1:
                value = scripts.elts[0]
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    entry = _path((PurePosixPath(spec).parent / value.value).as_posix(), files)
    except (SyntaxError, ValueError, RecursionError):
        pass
    settings = _text(read, setup)
    publisher = re.search(r'(?im)^AppPublisher[ \t]*=[ \t]*([^;\r\n]+)', settings)
    app_id = re.search(r'(?im)^AppId[ \t]*=[ \t]*(\{\{[A-F0-9-]{36}\})', settings)
    icon = _unique_file(files, lambda p: PurePosixPath(p).name.casefold() == (product + '.ico').casefold())
    extension = any(p.endswith('/package.json') for p in files) and 'extension' in components
    return {'composite': 'windows-suite', 'name': product, 'version': _s(release.get('version')),
            'technology': 'Python + Node.js / Tarayıcı eklentisi' if extension else 'Python / Windows',
            'entry': entry, 'recipe': recipe, 'icon': icon,
            'publisher': _s(publisher[1]) if publisher and '{' not in publisher[1] else '',
            'app_id': app_id[1][1:] if app_id else '',
            'test_recipe': 'python -m pytest -q tests'
            if any(p.startswith('tests/') and PurePosixPath(p).name.startswith('test_')
                   and p.endswith('.py') for p in files) else ''}


def declared_profile(paths, read):
    """Return factual identity plus non-executable test/build suggestions.

    The caller supplies only a bounded, validated source tree and manifest reader.
    For multiple possible entrypoints, no arbitrary first choice is made.
    """
    files = {str(n) for n in paths if isinstance(n, str) and '\\' not in n
             and '..' not in PurePosixPath(n).parts and not PurePosixPath(n).is_absolute()}
    data = _composite_profile(files, read)
    if data:
        return {key: value for key, value in data.items() if value}
    config = (_object(read, 'packpilot-package.json', files) or _object(read, 'pilotage-package.json', files))
    package = _object(read, 'package.json', files)
    py = _object(read, 'pyproject.toml', files)
    builder = _object(read, 'electron-builder.json', files)
    extension = _object(read, 'manifest.json', files)
    project = py.get('project') if isinstance(py.get('project'), dict) else {}
    tool = py.get('tool') if isinstance(py.get('tool'), dict) else {}
    poetry = tool.get('poetry') if isinstance(tool.get('poetry'), dict) else {}
    deps = {n for group in ('dependencies', 'devDependencies')
            for n in (package.get(group, {}) if isinstance(package.get(group), dict) else {})}
    scripts = package.get('scripts') if isinstance(package.get('scripts'), dict) else {}

    if package:
        electron = 'electron' in deps or 'electron-builder' in deps or any(
            n.startswith('@electron-forge/') for n in deps) or 'electron-builder.json' in files
        data['technology'] = ('Next.js + Electron' if electron and 'next' in deps else
                              'Electron' if electron else 'Next.js' if 'next' in deps else
                              'Node.js')
        data['name'] = _s(builder.get('productName') or package.get('productName') or package.get('name'))
        data['version'] = _s(package.get('version'))
        author = package.get('author')
        data['publisher'] = _s(author.get('name') if isinstance(author, dict) else author)
        build_config = package.get('build') if isinstance(package.get('build'), dict) else {}
        data['app_id'] = _s(builder.get('appId') or build_config.get('appId'))
        data['icon'] = _path(builder.get('icon') or build_config.get('icon'), files)
        data['entry'] = _path(package.get('main'), files)
        if not data['entry']:
            entries = {'desktop/main.js', 'main.js', 'src/main.js', 'index.js', 'src/index.js'}
            data['entry'] = _unique_file(files, entries.__contains__)
        for name in ('dist', 'package', 'make', 'build'):
            if _s(scripts.get(name)):
                data['recipe'] = 'npm run ' + name
                break
        if _s(scripts.get('test')):
            data['test_recipe'] = 'npm test'
    elif project or poetry or files.intersection(
            {'pyproject.toml', 'requirements.txt', 'setup.py', 'main.py', 'app.py', '__main__.py'}):
        data['technology'] = 'Python'
        data['name'] = _s(project.get('name') or poetry.get('name'))
        data['version'] = _s(project.get('version') or poetry.get('version'))
        authors = project.get('authors') or poetry.get('authors') or []
        if isinstance(authors, list) and authors:
            first = authors[0]
            data['publisher'] = _s(first.get('name') if isinstance(first, dict) else first)
        candidates = [p for p in ('main.py', 'app.py', 'src/main.py', '__main__.py') if p in files]
        entry = ''
        console_scripts = project.get('scripts') or poetry.get('scripts')
        if isinstance(console_scripts, dict) and len(console_scripts) == 1:
            target = _s(next(iter(console_scripts.values())))
            if re.fullmatch(r'[\w.]+:[\w.]+', target):
                module = target.split(':')[0].replace('.', '/')
                locations = {f'{prefix}{module}{suffix}' for prefix in ('', 'src/')
                             for suffix in ('.py', '/__init__.py')}
                entry = _unique_file(files, locations.__contains__)
        if entry or len(candidates) == 1:
            data['entry'] = entry or candidates[0]
        specs = sorted(p for p in files if p.endswith('.spec') and '/' not in p)
        if len(specs) == 1:
            data['recipe'] = specs[0]
        if any(p.startswith('tests/') and p.endswith('.py') for p in files):
            data['test_recipe'] = 'python -m pytest -q tests'
    if extension.get('manifest_version') in (2, 3) and not package:
        data['technology'] = 'Tarayıcı eklentisi'
        data['name'] = _s(extension.get('name'))
        data['version'] = _s(extension.get('version'))
        background = extension.get('background') if isinstance(extension.get('background'), dict) else {}
        data['entry'] = _path(background.get('service_worker'), files)
        if not data['entry']:
            choices = background.get('scripts') or []
            if isinstance(choices, list) and len(choices) == 1:
                data['entry'] = _path(choices[0], files)
        icons = extension.get('icons') if isinstance(extension.get('icons'), dict) else {}
        data['icon'] = next((_path(icons[k], files) for k in ('128', '48', '16')
                             if _path(icons.get(k), files)), '')
        data['recipe'] = 'manifest.json'
        data['publisher'] = _s(extension.get('author'))
    projects = {p for p in files if p.lower().endswith(('.csproj', '.fsproj', '.vbproj'))}
    tests = {p for p in projects if 'test' in PurePosixPath(p).stem.casefold()
             or any(part.casefold() in ('test', 'tests') for part in PurePosixPath(p).parts[:-1])}
    csproj = _unique_file(projects - tests, lambda p: True)
    if projects and 'technology' not in data:
        data['technology'] = '.NET'
    if csproj and data.get('technology') == '.NET':
        xml = _xml(read, csproj, files)
        if xml is not None and xml.tag.rsplit('}', 1)[-1] == 'Project':
            data.update(technology='.NET', entry=csproj, recipe=csproj,
                        name=_tag(xml, 'Product') or _tag(xml, 'AssemblyName') or PurePosixPath(csproj).stem,
                        version=_tag(xml, 'Version') or _tag(xml, 'VersionPrefix'),
                        publisher=_tag(xml, 'Company'), app_id=_tag(xml, 'ApplicationId'))
            icon = _tag(xml, 'ApplicationIcon')
            if icon:
                data['icon'] = _path((PurePosixPath(csproj).parent / icon.replace(chr(92), '/')).as_posix(), files)
            if len(tests) == 1:
                data['test_recipe'] = 'dotnet test ' + next(iter(tests))
    if 'technology' not in data and ('pom.xml' in files or 'build.gradle' in files or 'build.gradle.kts' in files):
        data['technology'] = 'Java'
        pom = _xml(read, 'pom.xml', files)
        if pom is not None and pom.tag.rsplit('}', 1)[-1] == 'project':
            # Only top-level fields; parent coordinates are not this project's identity.
            fields = {child.tag.rsplit('}', 1)[-1]: _s(child.text)
                      for child in pom if child.text}
            data.update(name=fields.get('name') or fields.get('artifactId', ''),
                        version=fields.get('version', ''),
                        publisher=_tag(next((c for c in pom if c.tag.rsplit('}', 1)[-1] == 'organization'),
                                            None), 'name'))
            data['recipe'] = 'pom.xml'
        elif 'build.gradle' in files or 'build.gradle.kts' in files:
            data['recipe'] = 'build.gradle' if 'build.gradle' in files else 'build.gradle.kts'
        props = _object(read, 'gradle.properties', files)
        if props:
            data['version'] = data.get('version') or _s(props.get('version'))
            data['name'] = data.get('name') or _s(props.get('name'))
        data['entry'] = _unique_file(files, lambda p: p.endswith('Application.java') and p.startswith('src/main/'))
        if any(p.startswith('src/test/') and p.endswith('.java') for p in files):
            data['test_recipe'] = 'mvn test' if 'pom.xml' in files else 'gradle test'
    if 'technology' not in data and 'CMakeLists.txt' in files:
        data['technology'] = 'C/C++'
        data['recipe'] = 'CMakeLists.txt'
        declaration = re.search(r'(?im)^\s*project\s*\(\s*([\w.-]+)([^)]*)\)',
                                _text(read, 'CMakeLists.txt'))
        if declaration:
            data['name'] = declaration[1]
            version = re.search(r'(?i)\bVERSION\s+(\d+(?:\.\d+){0,3})\b', declaration[2])
            if version:
                data['version'] = version[1]
        data['entry'] = _unique_file(files, lambda p: p.endswith(('.cpp', '.cc', '.c')) and
                                     PurePosixPath(p).name in ('main.cpp', 'main.cc', 'main.c'))
        if 'CMakePresets.json' in files:
            data['test_recipe'] = 'CMake test preset incelemesi gerekli'
    # Rust and Go have first-class build plans; read their root declarations too.
    # The module path in go.mod is a package identity, not necessarily an app
    # name. Never silently turn it into a GUI display name.
    if 'technology' not in data and 'Cargo.toml' in files:
        cargo = _object(read, 'Cargo.toml', files)
        pkg = cargo.get('package') if isinstance(cargo.get('package'), dict) else {}
        data['technology'] = 'Rust'
        data['name'] = _s(pkg.get('name'))
        data['version'] = _s(pkg.get('version'))
        data['publisher'] = _s(pkg.get('authors')[0]) if isinstance(pkg.get('authors'), list) and pkg['authors'] else ''
        data['recipe'] = 'Cargo.toml'
        if 'src/main.rs' in files:
            data['entry'] = 'src/main.rs'
        if any(p.startswith('tests/') and p.endswith('.rs') for p in files):
            data['test_recipe'] = 'cargo test'
    if 'technology' not in data and 'go.mod' in files:
        data['technology'] = 'Go'
        data['recipe'] = 'go.mod'
        if 'main.go' in files:
            data['entry'] = 'main.go'
        if any(p.endswith('_test.go') for p in files):
            data['test_recipe'] = 'go test ./...'
    # Gradle's plain properties file is decoded by the common reader, not JSON.
    # Project identity may also be declared directly as a quoted constant.
    java = config.get('java')
    if data.get('technology') == 'Java' and isinstance(java, dict):
        if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*\.jar', _s(java.get('main_jar'))):
            data['windows_package'] = 'jpackage'
    if data.get('technology') == 'Java' and not data.get('version'):
        gradle_file = 'build.gradle.kts' if 'build.gradle.kts' in files else 'build.gradle'
        gradle_text = _text(read, gradle_file) if gradle_file in files else ''
        declared_version = re.search(r'(?m)^\s*version\s*=\s*["\']([^"\'\r\n]+)["\']', gradle_text)
        if declared_version:
            data['version'] = _s(declared_version[1])
    # Directory.Build.props supplies the version to an SDK-style project when
    # the project file has no explicit version; never override its own value.
    if data.get('technology') == '.NET' and not data.get('version'):
        props = _xml(read, 'Directory.Build.props', files)
        if props is not None:
            data['version'] = _tag(props, 'Version') or _tag(props, 'VersionPrefix')
    # Flutter/Dart manifest is declarative; do not infer missing release version.
    if 'technology' not in data and 'pubspec.yaml' in files:
        data['technology'] = 'Flutter / Dart'
        data['recipe'] = 'pubspec.yaml'
        manifest = _text(read, 'pubspec.yaml')
        for field in ('name', 'version'):
            match = re.search(r'(?m)^' + field + r':\s*([A-Za-z0-9_.+\-]+)\s*(?:#.*)?$', manifest)
            if match:
                data[field] = _s(match[1])
        if 'lib/main.dart' in files:
            data['entry'] = 'lib/main.dart'
        if any(n.startswith('test/') and n.endswith('_test.dart') for n in files):
            data['test_recipe'] = 'flutter test'
    if data.get('version') and ('$' in data['version'] or '{' in data['version']):
        data.pop('version', None)
    if not data.get('version'):
        for name in ('VERSION.txt', 'VERSION'):
            version = _s(_text(read, name)) if name in files else ''
            if re.fullmatch(r'\d+(?:\.\d+){1,3}', version):
                data['version'] = version
                break
    from source_windows_recipe import SCRIPT_PATHS, inno_settings, installer_identity
    script = _unique_file(files, SCRIPT_PATHS.__contains__)
    if script:
        folder = PurePosixPath(script).parent
        installer = _unique_file(files, lambda name:
            PurePosixPath(name).parent == folder and name.lower().endswith('.iss'))
        if installer:
            text = _text(read, installer)
            identity = installer_identity(text, inno_settings(text))
            for key, value in identity.items():
                if value:
                    data[key] = value
            data.setdefault('technology', 'Windows · Inno Setup')
            data['recipe'] = script
    if not data.get('icon'):
        icons = ('desktop/assets/app.ico', 'assets/app.ico', 'icon.ico', 'app.ico',
                 'assets/app.png', 'icon.png', 'app.png')
        data['icon'] = next((p for p in icons if p in files), '')
    for target, candidates in {
        'name': (config.get('display_name'), config.get('name')),
        'version': (config.get('version'),),
        'publisher': (config.get('owner'), config.get('publisher')),
        'app_id': (config.get('app_id'),),
        'url': (config.get('url'),),
        'icon': (config.get('icon'),),
    }.items():
        for value in candidates:
            if target == 'icon':
                value = _path(value, files)
            else:
                value = _s(value)
            if value:
                data[target] = value
                break
    return {k: v for k, v in data.items() if isinstance(v, str) and v}
