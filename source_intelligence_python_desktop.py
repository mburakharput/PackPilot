"""Bounded, static desktop-Python metadata discovery.

No imports, attribute access, AST evaluation, configuration execution or external
asset reads. A GUI framework is scanned only when declared dependency evidence
has already identified it. All outputs remain non-authoritative observations.
"""
from __future__ import annotations

import ast
from pathlib import PurePosixPath
import re
import tomllib

MAX_TEXT = 128 * 1024
MAX_SOURCE_FILES = 32
MAX_MANIFEST_FILES = 32
MAX_RESULTS = 40
FRAMEWORKS = {'tkinter', 'customtkinter', 'kivy', 'flet', 'wxpython'}


def _relative(value):
    if not isinstance(value, str) or not value or len(value) > 260:
        return False
    if '\\' in value or ':' in value or '\x00' in value:
        return False
    p = PurePosixPath(value)
    return not p.is_absolute() and '..' not in p.parts and str(p) == value


def _body(path, read):
    value = read(path)
    if not isinstance(value, str) or len(value.encode('utf-8')) > MAX_TEXT:
        return None
    return value


def _lit(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        value = node.value.strip()
        return value if value and len(value) <= 200 else None
    return None


def _root_name(node):
    while isinstance(node, ast.Attribute):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


def _member(node):
    return node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else ''


def _source_frameworks(tree):
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split('.')[0].lower() for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split('.')[0].lower())
    return names & FRAMEWORKS | ({'wxpython'} if 'wx' in names else set())


# Static import fingerprints only. A syntactic import is a candidate,
# never evidence that the module is installed or that the program launches.
ENTRY_FRAMEWORKS = {
    'pyside6': 'PySide6 / Qt', 'pyqt6': 'PyQt6 / Qt',
    'pyqt5': 'PyQt5 / Qt', 'tkinter': 'Tkinter',
    'customtkinter': 'CustomTkinter', 'kivy': 'Kivy',
    'flet': 'Flet', 'wx': 'wxPython',
    'fastapi': 'FastAPI', 'django': 'Django', 'flask': 'Flask',
    'streamlit': 'Streamlit',
}


def detect_python_entry_frameworks(files, read, add):
    """Recognize imported frameworks in bounded, conventional entrypoints.

    Never imports source modules. In a mixed repository the routing layer must
    first establish Python family presence; do not activate this directly for
    arbitrary non-Python project files.
    """
    candidates = [p for p in sorted(files) if p.lower().endswith('.py') and
                  (PurePosixPath(p).name.lower() in
                   ('main.py', 'app.py', 'run.py', '__main__.py', 'gui.py',
                    'window.py', 'server.py', 'api.py', 'asgi.py', 'wsgi.py',
                    'manage.py', 'streamlit_app.py') or
                   PurePosixPath(p).name.lower().endswith(('_app.py', '_api.py')))]
    seen = set()
    for path in candidates[:MAX_SOURCE_FILES]:
        body = _body(path, read)
        if body is None:
            continue
        try:
            tree = ast.parse(body, filename=path)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
        for name in sorted(_source_frameworks(tree) | _entry_imports(tree)):
            if name not in ENTRY_FRAMEWORKS:
                continue
            marker = (path, name)
            if marker in seen:
                continue
            seen.add(marker)
            rule = 'tkinter.ast.stdlib_import' if name == 'tkinter' else 'python.ast.import'
            add('architecture', 'framework', ENTRY_FRAMEWORKS[name], path,
                rule, 'candidate')
    return {name for _, name in seen}


def _entry_imports(tree):
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split('.')[0].lower() for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split('.')[0].lower())
    return names & set(ENTRY_FRAMEWORKS)


def detect_tkinter_stdlib(files, read, add):
    """Find stdlib Tk imports in bounded application entry files.

    Tkinter is included with Python and rarely appears in requirements.txt.
    A plain import is a *candidate*, not runtime proof. This is an AST-only
    check and intentionally does not inspect every Python file in a repository.
    """
    source_paths = [p for p in sorted(files)
                    if p.lower().endswith('.py') and
                    (PurePosixPath(p).name.lower() in
                     ('main.py', 'app.py', 'run.py', '__main__.py', 'gui.py', 'window.py') or
                     PurePosixPath(p).name.lower().endswith('_app.py'))][:MAX_SOURCE_FILES]
    found = set()
    for path in source_paths:
        body = _body(path, read)
        if body is None:
            continue
        try:
            tree = ast.parse(body, filename=path)
        except (SyntaxError, ValueError, RecursionError, MemoryError):
            continue
        for node in ast.walk(tree):
            imported = []
            if isinstance(node, ast.Import):
                imported = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported = [node.module]
            if any(name == 'tkinter' or name.startswith('tkinter.') for name in imported):
                add('architecture', 'framework', 'Tkinter', path,
                    'tkinter.ast.stdlib_import', 'candidate')
                found.add('tkinter')
                break
    return found


def _add_literal_calls(tree, path, add, frameworks):
    # Call names are static observations, not proof that a call is reached.
    tk_owners = ({'customtkinter'} if 'customtkinter' in frameworks and 'tkinter' not in frameworks
                 else {'tkinter'} if 'tkinter' in frameworks and 'customtkinter' not in frameworks
                 else set())
    tk_rule = next(iter(tk_owners)) if tk_owners else 'tk'
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _member(node.func)
        root = _root_name(node.func)
        if 'tkinter' in frameworks or 'customtkinter' in frameworks:
            if name in ('title', 'wm_title') and len(node.args) == 1:
                value = _lit(node.args[0])
                if value:
                    add('architecture', 'tk_window_title', value, path, tk_rule + '.ast.title', 'candidate')
            if name in ('iconbitmap', 'iconphoto') and node.args:
                value = _lit(node.args[0])
                if value and _relative(value):
                    add('visuals', 'tk_icon_reference', value, path, tk_rule + '.ast.icon', 'candidate')
            if name.startswith('CTk') or name in ('Tk', 'Toplevel'):
                add('architecture', 'tk_widget_candidate', name, path, tk_rule + '.ast.widget', 'candidate')
        if 'flet' in frameworks and root in ('ft', 'flet'):
            if name in ('app', 'app_async'):
                add('architecture', 'flet_app_entry', name, path, 'flet.ast.entry', 'candidate')
            if name in ('Page', 'Window'):
                add('architecture', 'flet_widget_candidate', name, path, 'flet.ast.widget', 'candidate')
        if 'wxpython' in frameworks:
            if name in ('App', 'Frame', 'Dialog') and root in ('wx', 'wxpython'):
                add('architecture', 'wx_widget_candidate', name, path, 'wx.ast.widget', 'candidate')
            if name == 'SetTitle' and node.args:
                value = _lit(node.args[0])
                if value:
                    add('architecture', 'wx_window_title', value, path, 'wx.ast.title', 'candidate')
        if 'kivy' in frameworks and name in ('run', 'build'):
            if root in ('App', 'MDApp'):
                add('architecture', 'kivy_app_method_candidate', name, path, 'kivy.ast.entry', 'candidate')


def inspect_python_desktop(files, read, add, declared):
    """Inspect only declared desktop frameworks, retaining each evidence scope."""
    active = set(declared) & FRAMEWORKS
    if not active:
        return
    source_paths = [p for p in sorted(files) if p.lower().endswith('.py') and
                    (PurePosixPath(p).name.lower() in
                     ('main.py', 'app.py', 'run.py', '__main__.py', 'gui.py', 'window.py') or
                     PurePosixPath(p).name.lower().endswith('_app.py'))][:MAX_SOURCE_FILES]
    for path in source_paths:
        body = _body(path, read)
        if body is None:
            continue
        try:
            tree = ast.parse(body, filename=path)
        except (SyntaxError, ValueError, RecursionError):
            continue
        detected = _source_frameworks(tree) & active
        for framework in sorted(detected):
            add('architecture', 'python_gui_import', framework, path,
                framework + '.ast.import', 'declared')
        if detected:
            _add_literal_calls(tree, path, add, detected)

    if 'kivy' in active:
        kv_files = [p for p in sorted(files) if p.lower().endswith('.kv')][:MAX_MANIFEST_FILES]
        for path in kv_files:
            body = _body(path, read)
            if body is None:
                continue
            add('architecture', 'kivy_kv_file', path, path, 'kivy.kv.file', 'declared')
            for line in body.splitlines()[:500]:
                match = re.fullmatch(r'\s*#:\s*import\s+([A-Za-z_]\w*)\s+([A-Za-z_][\w.]*)\s*', line)
                if match:
                    add('dependencies', 'kivy_kv_import', match.group(2), path,
                        'kivy.kv.import', 'candidate')
                match = re.fullmatch(r'\s*<([A-Za-z_]\w*)(?:@([A-Za-z_]\w*))?>:\s*', line)
                if match:
                    add('architecture', 'kivy_widget_rule', match.group(1), path,
                        'kivy.kv.rule', 'declared')

    if 'flet' in active:
        manifest_paths = [p for p in sorted(files) if PurePosixPath(p).name.lower() == 'pyproject.toml'][:MAX_MANIFEST_FILES]
        for path in manifest_paths:
            raw = read(path)
            if isinstance(raw, dict):
                doc = raw
            elif isinstance(raw, str) and len(raw.encode('utf-8')) <= MAX_TEXT:
                try:
                    doc = tomllib.loads(raw)
                except (ValueError, TypeError):
                    continue
            else:
                continue
            tool = doc.get('tool') if isinstance(doc.get('tool'), dict) else {}
            flet = tool.get('flet')
            if not isinstance(flet, dict):
                continue
            add('architecture', 'flet_config', path, path, 'flet.pyproject', 'declared')
            for key in ('product', 'company', 'copyright', 'org', 'bundle_id'):
                value = flet.get(key)
                if isinstance(value, str) and value.strip() and len(value) <= 200:
                    add('architecture', 'flet_' + key, value.strip(), path,
                        'flet.pyproject.' + key, 'declared')
            splash = flet.get('splash')
            if isinstance(splash, dict):
                value = splash.get('image')
                if _relative(value) and str(PurePosixPath(path).parent / value) in files:
                    add('visuals', 'flet_splash_image', str(PurePosixPath(path).parent / value),
                        path, 'flet.pyproject.splash', 'declared')
            for key in ('icon',):
                value = flet.get(key)
                resolved = str(PurePosixPath(path).parent / value) if isinstance(value, str) else ''
                if _relative(value) and resolved in files:
                    add('visuals', 'flet_icon', resolved, path, 'flet.pyproject.icon', 'declared')
