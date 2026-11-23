"""Bounded static discovery of Qt UI/resources and PyInstaller EXE declarations.

Never loads Python modules, Qt resources or source-controlled code. XML documents
with DTD/entities are rejected; Python AST is inspected without evaluation.
"""
from __future__ import annotations

import ast
from pathlib import PurePosixPath
import re
import xml.etree.ElementTree as ET

MAX_DOCUMENTS = 80
MAX_SOURCE = 128 * 1024
MAX_OBSERVATIONS = 32


def _safe_relative(path: str) -> bool:
    if not isinstance(path, str) or not path or '\\' in path or ':' in path or '\x00' in path:
        return False
    p = PurePosixPath(path)
    return not p.is_absolute() and '..' not in p.parts and str(p) == path


def _xml(value):
    if not isinstance(value, str) or len(value.encode('utf-8')) > MAX_SOURCE:
        return None
    if re.search(r'<!\s*(?:DOCTYPE|ENTITY)\b', value, flags=re.I):
        return None
    try:
        return ET.fromstring(value)
    except ET.ParseError:
        return None


def _literal_string(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def inspect_python_gui(files, read, add, *, scan_qt=True, scan_spec=True):
    """Emit candidate or declared facts for Qt and PyInstaller source files."""
    # Qt's UI and resource definitions may exist in either Python or C++ apps.
    # This reader is called only for projects detected as Python-family projects.
    resources = [p for p in sorted(files) if scan_qt and p.lower().endswith('.qrc')][:MAX_DOCUMENTS]
    forms = [p for p in sorted(files) if scan_qt and p.lower().endswith('.ui')][:MAX_DOCUMENTS]
    specs = [p for p in sorted(files) if scan_spec and p.lower().endswith('.spec')][:MAX_DOCUMENTS]

    for path in resources:
        root = _xml(read(path))
        if root is None or root.tag != 'RCC':
            continue
        add('architecture', 'qt_resource_manifest', path, path, 'qt.qrc', 'declared')
        count = 0
        for qresource in root.findall('qresource'):
            prefix = qresource.attrib.get('prefix', '')
            for item in qresource.findall('file'):
                if count >= MAX_OBSERVATIONS:
                    break
                asset = (item.text or '').strip()
                # Qt resource file paths are relative to the .qrc parent.
                if not _safe_relative(asset) or asset.startswith('/'):
                    continue
                resolved = str(PurePosixPath(path).parent / asset)
                if not _safe_relative(resolved) or resolved not in files:
                    continue
                count += 1
                add('structure', 'qt_embedded_resource', resolved, path, 'qt.qrc.file', 'declared')
                if resolved.lower().endswith(('.ico', '.png', '.svg', '.icns')):
                    alias = item.attrib.get('alias', '')
                    virtual = prefix.rstrip('/') + '/' + (alias or PurePosixPath(asset).name)
                    add('visuals', 'qt_resource_asset', resolved, path, 'qt.qrc.asset', 'declared')
                    if 'icon' in (virtual + ' ' + resolved).lower() or resolved.lower().endswith('.ico'):
                        add('visuals', 'qt_icon_candidate', resolved, path, 'qt.qrc.icon', 'candidate')

    for path in forms:
        root = _xml(read(path))
        if root is None or root.tag != 'ui':
            continue
        cls = root.findtext('class')
        if cls:
            add('architecture', 'qt_ui_class', cls, path, 'qt.ui.class', 'declared')
        widget = root.find('widget')
        if widget is not None:
            kind = widget.attrib.get('class')
            if kind in ('QMainWindow', 'QDialog', 'QWidget'):
                add('architecture', 'qt_widget_type', kind, path, 'qt.ui.widget', 'declared')
            for prop in widget.findall('property'):
                if prop.attrib.get('name') == 'windowTitle':
                    title = prop.findtext('string')
                    if title and title.strip():
                        # Window title is not automatically the executable/product name.
                        add('architecture', 'qt_window_title', title.strip(), path,
                            'qt.ui.windowTitle', 'declared')

    for path in specs:
        source = read(path)
        if not isinstance(source, str) or len(source.encode('utf-8')) > MAX_SOURCE:
            continue
        try:
            tree = ast.parse(source, filename=path)
        except (SyntaxError, ValueError, RecursionError):
            continue
        add('build', 'pyinstaller_spec', path, path, 'pyinstaller.spec', 'candidate')
        # The syntax is read, but PyInstaller and Python code are NEVER executed.
        # Only literal Analysis lists are accepted. Expressions, pathlib calls,
        # environment expansion and computed variables are deliberately ignored.
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue
            if node.func.id == 'Analysis':
                for arg in node.keywords:
                    if arg.arg not in ('hiddenimports', 'datas', 'binaries'):
                        continue
                    try:
                        value = ast.literal_eval(arg.value)
                    except (ValueError, TypeError, MemoryError, RecursionError, SyntaxError):
                        continue
                    if not isinstance(value, (list, tuple)):
                        continue
                    for item in value[:MAX_OBSERVATIONS]:
                        if arg.arg == 'hiddenimports':
                            if (isinstance(item, str) and len(item) <= 120 and
                                    re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.]*', item)):
                                add('dependencies', 'pyinstaller_hidden_import', item, path,
                                    'pyinstaller.spec.Analysis.hiddenimports', 'declared')
                        elif isinstance(item, (list, tuple)) and len(item) == 2:
                            source, destination = item
                            # Record paths without following them or assuming
                            # inclusion: PyInstaller may resolve wildcards later.
                            if (_safe_relative(source) and _safe_relative(destination) and
                                    len(source) <= 200 and len(destination) <= 200 and
                                    '*' not in source and '?' not in source):
                                add('build', 'pyinstaller_' + arg.arg, source + ' -> ' + destination,
                                    path, 'pyinstaller.spec.Analysis.' + arg.arg, 'declared')
                continue
            if node.func.id != 'EXE':
                continue
            for arg in node.keywords:
                if arg.arg not in ('name', 'icon'):
                    continue
                value = _literal_string(arg.value)
                if not value or not _safe_relative(value):
                    continue
                if arg.arg == 'name':
                    add('build', 'pyinstaller_exe_name', value, path,
                        'pyinstaller.spec.EXE.name', 'declared')
                elif arg.arg == 'icon':
                    full = str(PurePosixPath(path).parent / value)
                    if _safe_relative(full) and full in files:
                        add('visuals', 'pyinstaller_icon', full, path,
                            'pyinstaller.spec.EXE.icon', 'declared')


def inspect_qt_qml_qmake(files, read, add):
    """Inspect literal QML module imports and qmake assignments, not expressions."""
    qml = [p for p in sorted(files) if p.lower().endswith('.qml')][:MAX_DOCUMENTS]
    projects = [p for p in sorted(files) if p.lower().endswith(('.pro', '.pri'))][:MAX_DOCUMENTS]
    for path in qml:
        source = read(path)
        if not isinstance(source, str) or len(source.encode('utf-8')) > MAX_SOURCE:
            continue
        add('architecture', 'qt_qml_file', path, path, 'qt.qml.file', 'candidate')
        for line in source.splitlines()[:500]:
            match = re.fullmatch(r'\s*import\s+(Qt[A-Za-z0-9_.]+)(?:\s+([0-9]+(?:\.[0-9]+)*))?(?:\s+as\s+[A-Za-z_][A-Za-z0-9_]*)?\s*', line)
            if match:
                add('dependencies', 'qt_qml_module', match.group(1), path, 'qt.qml.import', 'declared')
    for path in projects:
        source = read(path)
        if not isinstance(source, str) or len(source.encode('utf-8')) > MAX_SOURCE:
            continue
        add('build', 'qt_qmake_project', path, path, 'qt.qmake.project', 'candidate')
        for line in source.splitlines()[:400]:
            match = re.fullmatch(r'\s*(TARGET|VERSION|TEMPLATE|ICON|RC_ICONS|QT)\s*(=|\+=)\s*([^#\r\n]+?)\s*', line)
            if not match:
                continue
            key, operator, value = match.groups()
            value = value.strip()
            if '$' in value or '\\' in value or not value or len(value) > 200:
                continue
            if key in ('ICON', 'RC_ICONS'):
                full = str(PurePosixPath(path).parent / value)
                if _safe_relative(value) and _safe_relative(full) and full in files:
                    add('visuals', 'qt_qmake_icon', full, path, 'qt.qmake.icon', 'declared')
            elif key == 'QT':
                for module in value.split()[:20]:
                    if re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]*', module):
                        add('dependencies', 'qt_module', module, path, 'qt.qmake.qt', 'declared')
            elif operator == '=' and re.fullmatch(r'[\w. -]{1,128}', value):
                add('build', 'qt_qmake_' + key.lower(), value, path, 'qt.qmake.' + key.lower(), 'declared')
