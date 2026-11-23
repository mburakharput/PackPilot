"""Read-only, bounded C/C++ project evidence for the common source catalogue.

CMake/qmake/Meson/Autotools scripts are *not* evaluated. Only direct, literal
manifest declarations become facts. No build command or project file executes.
"""
from __future__ import annotations

from pathlib import PurePosixPath
import json
import re
import xml.etree.ElementTree as ET

MAX_SOURCE = 128 * 1024
MAX_PROJECTS = 120
MAX_DEPS = 80
PROJECT_NAMES = {'CMakeLists.txt', 'CMakePresets.json', 'CMakeUserPresets.json',
                 'meson.build', 'meson_options.txt', 'meson.options', 'Makefile',
                 'GNUmakefile', 'makefile', 'configure.ac', 'configure.in',
                 'vcpkg.json', 'vcpkg-configuration.json', 'conanfile.txt',
                 'conanfile.py', 'platformio.ini', 'CMakeCache.txt'}
SUFFIXES = ('.vcxproj', '.vcxproj.filters', '.pro', '.pri', '.qrc', '.sln', '.slnx',
            '.props', '.targets', '.rc')
CMAKE_FIELDS = {'VERSION': 'version', 'DESCRIPTION': 'description', 'HOMEPAGE_URL': 'homepage', 'LANGUAGES': 'languages'}
SAFE_LITERAL = re.compile(r'^[\w][\w .+@/:-]{0,180}$', re.UNICODE)
PKG_LITERAL = re.compile(r'^[A-Za-z0-9][\w.+-]{0,110}$')


def _text(value):
    return value if isinstance(value, str) and len(value) <= MAX_SOURCE else None


def _literal(value):
    if not isinstance(value, str):
        return None
    value = value.strip().strip('"\'')
    if not value or len(value) > 180 or any(x in value for x in ('${', '$(', '$<', '@', '\n', '\r', ';', '`')):
        return None
    return value if SAFE_LITERAL.fullmatch(value) else None


def _commands(text):
    """Lex plain CMake commands; skip line comments, quoted and bracketed text.

    This is deliberately not a CMake evaluator. Any ambiguous/interpolated
    arguments remain candidates rather than trusted values.
    """
    pattern = re.compile(r'(?im)^\s*(project|find_package|add_executable|add_library|enable_testing|add_test|include|install|set)\s*\(')
    for hit in pattern.finditer(text):
        pos, depth, quote = hit.end(), 1, False
        while pos < len(text) and depth:
            c = text[pos]
            if c == '"' and (pos == 0 or text[pos - 1] != '\\'):
                quote = not quote
            elif not quote:
                if c == '#':
                    nxt = text.find('\n', pos)
                    pos = len(text) if nxt < 0 else nxt
                    continue
                if c == '(':
                    depth += 1
                if c == ')':
                    depth -= 1
            pos += 1
        if depth == 0:
            yield hit.group(1).lower(), text[hit.end():pos-1]


def _tokens(args):
    # Simple quoted strings are supported; interpolation is *not* evaluated.
    return re.findall(r'"[^"\n]*"|[^\s]+', args)[:100]


def _inspect_cmake(path, doc, add, files=()):
    add('architecture', 'technology', 'C / C++', path, 'cmake-manifest', 'declared')
    add('build', 'system', 'CMake', path, 'cmake-manifest', 'declared')
    add('structure', 'project_manifest', path, path, 'cmake-manifest', 'declared')
    for cmd, args in _commands(doc):
        tokens = _tokens(args)
        if not tokens:
            continue
        if cmd == 'project':
            name = _literal(tokens[0])
            if name:
                add('architecture', 'declared_name', name, path, 'cmake.project', 'declared')
            for index in range(1, len(tokens)-1):
                key = tokens[index].upper()
                if key in CMAKE_FIELDS:
                    value = _literal(tokens[index+1])
                    if value:
                        add('architecture', CMAKE_FIELDS[key], value, path, 'cmake.project.' + key.lower(), 'declared')
        elif cmd == 'find_package':
            pkg = _literal(tokens[0])
            if pkg and PKG_LITERAL.fullmatch(pkg):
                add('dependencies', 'cmake_package', pkg, path, 'cmake.find_package', 'declared')
                if pkg.casefold().startswith('qt'):
                    add('architecture', 'framework', 'Qt', path, 'cmake.find_package', 'declared')
                if pkg.casefold().startswith('wxwidgets'):
                    add('architecture', 'framework', 'wxWidgets', path, 'cmake.find_package', 'declared')
        elif cmd in ('add_executable', 'add_library'):
            target = _literal(tokens[0])
            if target:
                add('build', 'target_' + ('executable' if cmd == 'add_executable' else 'library'),
                    target, path, 'cmake.' + cmd, 'declared')
                for token in tokens[1:101]:
                    if (re.fullmatch(r'[A-Za-z0-9_./-]+\.(?:c|cc|cpp|cxx|m|mm)', token)
                            and not PurePosixPath(token).is_absolute() and '..' not in PurePosixPath(token).parts):
                        source = (PurePosixPath(path).parent / token).as_posix()
                        if source in files:
                            add('build', 'target_source', source, path, 'cmake.target.source', 'declared')
        elif cmd in ('add_test', 'enable_testing'):
            add('quality', 'test_system', 'CTest', path, 'cmake.' + cmd, 'declared')
        elif cmd == 'install':
            add('installer', 'configuration', 'CMake install rules', path, 'cmake.install', 'declared')


def _inspect_meson(path, doc, add):
    add('architecture', 'technology', 'C / C++', path, 'meson-manifest', 'declared')
    add('build', 'system', 'Meson', path, 'meson-manifest', 'declared')
    # Only direct literal project declarations. Meson is Python-like, not Python.
    match = re.search(r"(?m)^\s*project\s*\(\s*(['\"])([^'\"\r\n]+)\1", doc)
    if match:
        name = _literal(match.group(2))
        if name:
            add('architecture', 'declared_name', name, path, 'meson.project', 'declared')
    for match in list(re.finditer(r"\bdependency\s*\(\s*(['\"])([A-Za-z0-9_.+\-]+)\1", doc))[:MAX_DEPS]:
        add('dependencies', 'meson_dependency', match.group(2), path, 'meson.dependency', 'declared')
    if re.search(r'(?m)^\s*test\s*\(', doc):
        add('quality', 'test_system', 'Meson test', path, 'meson.test', 'declared')


def _inspect_qmake(path, doc, add):
    add('architecture', 'framework', 'Qt / qmake', path, 'qmake-project', 'declared')
    add('build', 'system', 'qmake', path, 'qmake-project', 'declared')
    for line in doc.splitlines()[:2000]:
        line = line.split('#', 1)[0].strip()
        match = re.fullmatch(r'(TARGET|VERSION|TEMPLATE|QT|ICON|RC_ICONS)\s*([+:]?=)\s*(.+)', line)
        if not match:
            continue
        key, operator, raw = match.groups()
        if operator != '=' and key in ('TARGET', 'VERSION', 'TEMPLATE', 'ICON', 'RC_ICONS'):
            continue
        if key == 'QT':
            for item in raw.split()[:20]:
                if PKG_LITERAL.fullmatch(item):
                    add('dependencies', 'qt_module', item, path, 'qmake.qt', 'declared')
        else:
            value = _literal(raw)
            if value:
                group, field = {'TARGET': ('architecture','declared_name'),
                                'VERSION': ('architecture','version'),
                                'TEMPLATE': ('build','target_type'),
                                'ICON': ('visuals','declared_icon'),
                                'RC_ICONS': ('visuals','declared_icon')}[key]
                add(group, field, value, path, 'qmake.' + key.lower(), 'declared')


def _inspect_vcpkg(path, doc, add):
    if isinstance(doc, str):
        try:
            doc = json.loads(doc)
        except (ValueError, TypeError):
            return
    if not isinstance(doc, dict):
        return
    add('dependencies', 'package_manager', 'vcpkg', path, 'vcpkg-manifest', 'declared')
    for field, dest in (('name','declared_name'), ('version-string','version'), ('version','version')):
        val = _literal(doc.get(field))
        if val:
            add('architecture', dest, val, path, 'vcpkg.' + field, 'declared')
    for item in doc.get('dependencies', [])[:MAX_DEPS] if isinstance(doc.get('dependencies'), list) else []:
        name = item if isinstance(item, str) else item.get('name') if isinstance(item, dict) else None
        if isinstance(name, str) and PKG_LITERAL.fullmatch(name):
            add('dependencies', 'vcpkg', name, path, 'vcpkg.dependencies', 'declared')


def _inspect_conan(path, doc, add):
    if path.endswith('.txt'):
        section = None
        for line in doc.splitlines()[:2000]:
            line = line.strip()
            if line.startswith('[') and line.endswith(']'):
                section = line[1:-1].lower()
            elif section in ('requires', 'tool_requires') and line and not line.startswith(('#', ';')):
                value = _literal(line)
                if value:
                    add('dependencies', 'conan_' + section, value, path, 'conan.requirement', 'declared')
    else:
        add('dependencies', 'package_manager', 'Conan (Python recipe, not executed)', path, 'conan-recipe', 'candidate')


def _inspect_vcxproj(path, doc, add):
    if re.search(r'<!\s*(DOCTYPE|ENTITY)\b', doc, re.I):
        return
    try:
        root = ET.fromstring(doc)
    except (ET.ParseError, ValueError, RecursionError):
        return
    add('architecture', 'technology', 'C / C++', path, 'visual-cpp-project', 'declared')
    add('build', 'system', 'MSBuild / Visual C++', path, 'visual-cpp-project', 'declared')
    for group in root.iter():
        if group.tag.rsplit('}', 1)[-1] != 'PropertyGroup' or 'Condition' in group.attrib:
            continue
        for node in group:
            key = node.tag.rsplit('}', 1)[-1]
            if 'Condition' in node.attrib:
                continue
            value = _literal(node.text)
            if not value:
                continue
            if key == 'ProjectName':
                add('architecture', 'declared_name', value, path, 'vcxproj.ProjectName', 'declared')
            elif key in ('TargetName', 'TargetExt'):
                add('build', key.lower(), value, path, 'vcxproj.' + key, 'declared')
            elif key == 'WindowsTargetPlatformVersion':
                add('dependencies', 'windows_sdk', value, path, 'vcxproj.WindowsSDK', 'declared')
            elif key == 'ConfigurationType':
                add('build', 'target_type', value, path, 'vcxproj.ConfigurationType', 'declared')


def inspect_cpp(files, get, add):
    """Append passive C/C++ evidence using the catalogue's bounded callbacks."""
    candidates = sorted(path for path in files if PurePosixPath(path).name in PROJECT_NAMES
                        or path.lower().endswith(SUFFIXES))[:MAX_PROJECTS]
    for path in candidates:
        name = PurePosixPath(path).name
        if name in ('CMakeUserPresets.json', 'CMakeCache.txt'):
            # Machine-local configuration isn't authoritative project metadata.
            add('structure', 'local_build_configuration', path, path, 'local-config', 'candidate')
            continue
        data = get(path)
        doc = _text(data)
        if name == 'CMakeLists.txt' and doc is not None:
            _inspect_cmake(path, doc, add, files)
        elif name == 'meson.build' and doc is not None:
            _inspect_meson(path, doc, add)
        elif path.lower().endswith('.pro') and doc is not None:
            _inspect_qmake(path, doc, add)
        elif name == 'vcpkg.json':
            _inspect_vcpkg(path, data, add)
        elif name.startswith('conanfile') and doc is not None:
            _inspect_conan(path, doc, add)
        elif path.lower().endswith('.vcxproj') and doc is not None:
            _inspect_vcxproj(path, doc, add)
        elif name == 'CMakePresets.json':
            if isinstance(data, str):
                try:
                    data = json.loads(data)
                except (TypeError, ValueError):
                    data = None
            if isinstance(data, dict):
                for preset in data.get('configurePresets', [])[:MAX_DEPS] if isinstance(data.get('configurePresets'), list) else []:
                    if not isinstance(preset, dict):
                        continue
                    generator = _literal(preset.get('generator'))
                    if generator:
                        add('build', 'generator', generator, path, 'cmake.configurePresets', 'declared')
        elif name in ('Makefile', 'GNUmakefile', 'makefile'):
            add('build', 'system', 'Make', path, 'makefile-name', 'candidate')
        elif name in ('configure.ac', 'configure.in'):
            add('build', 'system', 'Autotools', path, 'autotools-input', 'candidate')
        elif path.lower().endswith('.sln') or path.lower().endswith('.slnx'):
            add('structure', 'solution', path, path, 'visual-studio-solution', 'candidate')
        elif path.lower().endswith('.qrc'):
            add('visuals', 'qt_resource_file', path, path, 'qt-resource-file', 'candidate')
        elif path.lower().endswith('.rc'):
            add('visuals', 'windows_resource_file', path, path, 'windows-resource-file', 'candidate')
