"""Bounded, read-only supplementary Python ecosystem evidence.

Only literal allowlisted declarations are extracted. No source evaluation, command
execution, environment-variable expansion, recursive includes or secret values.
"""
from __future__ import annotations

import configparser
from pathlib import PurePosixPath
import re
import tomllib

MAX_BYTES = 128 * 1024
MAX_MANIFESTS = 48
MAX_VALUES = 32
_NAME = re.compile(r'^[A-Za-z_][A-Za-z0-9_.]*(?::[A-Za-z_][A-Za-z0-9_.]*)?$')
_APP_ID = re.compile(r'^[A-Za-z][A-Za-z0-9_.-]{0,127}$')


def _safe_file(path):
    if not isinstance(path, str) or not path or len(path) > 260 or '\\' in path or ':' in path or '\x00' in path:
        return False
    p = PurePosixPath(path)
    return not p.is_absolute() and '..' not in p.parts and str(p) == path


def _document(path, reader):
    try:
        data = reader(path)
    except (OSError, KeyError, TypeError, ValueError, UnicodeError):
        return None
    if isinstance(data, dict):
        return data
    if not isinstance(data, str) or len(data.encode('utf-8')) > MAX_BYTES:
        return None
    try:
        if path.lower().endswith('.toml'):
            return tomllib.loads(data)
        if path.lower().endswith(('.cfg', '.spec', '.ini')):
            cfg = configparser.ConfigParser(interpolation=None, strict=True)
            cfg.read_string(data)
            return {s: dict(cfg.items(s)) for s in cfg.sections()}
    except (ValueError, configparser.Error):
        return None
    return None


def _bounded_string(value, *, max_length=180):
    return isinstance(value, str) and 0 < len(value.strip()) <= max_length and '\x00' not in value and '\n' not in value


def inspect_python_ecosystem(files, read, add, active_frameworks):
    """Extract Python-wide and framework-specific declarations from safe files.

    ``active_frameworks`` is calculated from declared dependency evidence. A
    framework reader never executes merely because its name appears in an
    arbitrary file's content.
    """
    active = set(active_frameworks)
    manifests = [p for p in sorted(files) if PurePosixPath(p).name.lower() in
                 ('pyproject.toml', 'setup.cfg', 'buildozer.spec', 'pytest.ini',
                  'tox.ini', '.coveragerc')][:MAX_MANIFESTS]
    for path in manifests:
        basename = PurePosixPath(path).name.lower()
        if basename == 'buildozer.spec' and 'kivy' not in active:
            continue
        doc = _document(path, read)
        if not isinstance(doc, dict):
            continue
        if basename == 'pyproject.toml':
            project = doc.get('project') if isinstance(doc.get('project'), dict) else {}
            for key in ('scripts', 'gui-scripts'):
                entries = project.get(key)
                if isinstance(entries, dict):
                    for name, target in list(entries.items())[:MAX_VALUES]:
                        if _bounded_string(name, max_length=100) and _bounded_string(target) and _NAME.fullmatch(target):
                            add('architecture', 'python_' + key.replace('-', '_'),
                                f'{name}={target}', path, 'python.entrypoint.' + key, 'declared')
            tools = doc.get('tool') if isinstance(doc.get('tool'), dict) else {}
            pytest_cfg = tools.get('pytest') if isinstance(tools.get('pytest'), dict) else {}
            ini = pytest_cfg.get('ini_options') if isinstance(pytest_cfg.get('ini_options'), dict) else {}
            if isinstance(ini.get('testpaths'), list):
                for entry in ini['testpaths'][:MAX_VALUES]:
                    if _safe_file(entry):
                        add('quality', 'pytest_test_path', entry, path,
                            'python.pytest.testpaths', 'declared')
            for key, rule in (('ruff', 'ruff'), ('mypy', 'mypy'), ('pyright', 'pyright'),
                              ('coverage', 'coverage'), ('black', 'black'), ('isort', 'isort')):
                if isinstance(tools.get(key), dict):
                    add('quality', 'python_quality_tool', rule, path,
                        'python.quality.' + key, 'declared')
            # Optional, literal interpreter support; no environment execution.
            python_constraint = project.get('requires-python')
            if _bounded_string(python_constraint, max_length=100):
                add('dependencies', 'python_interpreter_constraint', python_constraint,
                    path, 'python.project.requires-python', 'declared')
        if basename == 'setup.cfg':
            options = doc.get('options') if isinstance(doc.get('options'), dict) else {}
            for key in ('entry_points',):
                if isinstance(options.get(key), str):
                    add('architecture', 'python_entrypoint_declaration', key, path,
                        'python.setuptools.entry_points', 'candidate')
            entries = doc.get('options.entry_points') if isinstance(doc.get('options.entry_points'), dict) else {}
            for group in ('console_scripts', 'gui_scripts'):
                for line in str(entries.get(group, '')).splitlines()[:MAX_VALUES]:
                    line = line.strip()
                    if '=' not in line:
                        continue
                    name, target = [part.strip() for part in line.split('=', 1)]
                    if _bounded_string(name, max_length=100) and _NAME.fullmatch(target):
                        add('architecture', 'python_' + group, f'{name}={target}',
                            path, 'python.setuptools.' + group, 'declared')
        if basename in ('pytest.ini', 'tox.ini'):
            section = doc.get('pytest') if basename == 'pytest.ini' else doc.get('tox')
            if isinstance(section, dict):
                key = 'testpaths' if basename == 'pytest.ini' else 'envlist'
                value = section.get(key)
                if _bounded_string(value):
                    # A config reference is enough to discover quality tooling;
                    # no tox commands or environment variables are evaluated.
                    add('quality', 'python_' + key, value, path,
                        'python.' + basename + '.' + key, 'declared')
        if basename == 'buildozer.spec':
            app = doc.get('app') if isinstance(doc.get('app'), dict) else {}
            for key in ('title', 'package.name', 'package.domain', 'version', 'orientation'):
                value = app.get(key)
                if _bounded_string(value) and (key != 'package.name' or _APP_ID.fullmatch(value)):
                    add('architecture', 'kivy_buildozer_' + key.replace('.', '_'),
                        value, path, 'kivy.buildozer.' + key, 'declared')
            for key in ('icon.filename', 'presplash.filename'):
                value = app.get(key)
                target = str(PurePosixPath(path).parent / value) if isinstance(value, str) else ''
                if _safe_file(value) and target in files:
                    add('visuals', 'kivy_' + key.replace('.', '_'), target, path,
                        'kivy.buildozer.' + key, 'declared')
            requirements = app.get('requirements')
            if _bounded_string(requirements, max_length=1024):
                for package in requirements.split(',')[:MAX_VALUES]:
                    package = package.strip()
                    if re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_.-]*(?:[<>=!~]=?[\w.]+)?', package):
                        add('dependencies', 'kivy_buildozer_requirement', package, path,
                            'kivy.buildozer.requirements', 'declared')
            for key in ('android.permissions', 'android.api', 'android.minapi', 'android.archs'):
                value = app.get(key)
                if _bounded_string(value) and re.fullmatch(r'[\w.,\s-]{1,180}', value):
                    add('build', 'kivy_' + key.replace('.', '_'), value, path,
                        'kivy.buildozer.' + key, 'declared')
            add('installer', 'kivy_buildozer_manifest', path, path,
                'kivy.buildozer.package', 'candidate')
    # Identify conventional web deployment entrypoints without preserving raw
    # executable command strings (which may contain tokens or env expansion).
    if active.intersection({'fastapi', 'django', 'flask', 'streamlit'}):
        paths = [p for p in sorted(files) if PurePosixPath(p).name == 'Procfile'][:8]
        for path in paths:
            try:
                body = read(path)
            except (OSError, KeyError, ValueError, TypeError, UnicodeError):
                continue
            if not isinstance(body, str) or len(body.encode('utf-8')) > MAX_BYTES:
                continue
            for line in body.splitlines()[:32]:
                match = re.match(r'^\s*(web|worker):\s*(gunicorn|uvicorn|hypercorn|waitress|daphne|streamlit|python)(?:\s|$)', line)
                if match:
                    add('build', 'python_deployment_runner', match.group(2), path,
                        'python.procfile.runner', 'candidate')
                    add('structure', 'python_deployment_process', match.group(1), path,
                        'python.procfile.process', 'candidate')
