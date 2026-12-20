"""Bounded static package-content and distribution evidence for Python projects.

Only declarative patterns are inspected. Globs are never expanded, build hooks
never imported, and repository files are never executed. Manifest values are
project-level facts, not permissions to package or publish software.
"""
from __future__ import annotations

import configparser
from pathlib import PurePosixPath
import re
import tomllib

MAX_FILES = 48
MAX_BYTES = 128 * 1024
MAX_ENTRIES = 32
_SAFE_PATTERN = re.compile(r'^[A-Za-z0-9_./*?+@-]{1,180}$')
_SAFE_MODULE = re.compile(r'^[A-Za-z_][A-Za-z0-9_.-]{0,127}$')
_MANIFEST = {'include', 'exclude', 'recursive-include', 'recursive-exclude',
             'global-include', 'global-exclude', 'graft', 'prune'}


def _safe_path(value):
    if not isinstance(value, str) or not _SAFE_PATTERN.fullmatch(value):
        return False
    path = PurePosixPath(value)
    return not path.is_absolute() and '..' not in path.parts and str(path) == value


def _document(path, read):
    try:
        raw = read(path)
    except (OSError, KeyError, TypeError, ValueError, UnicodeError):
        return {}
    if isinstance(raw, dict):
        return raw
    if not isinstance(raw, str) or len(raw.encode('utf-8')) > MAX_BYTES:
        return {}
    try:
        if path.lower().endswith('.toml'):
            return tomllib.loads(raw)
        parser = configparser.ConfigParser(interpolation=None, strict=True)
        parser.read_string(raw)
        return {key: dict(parser.items(key)) for key in parser.sections()}
    except (ValueError, configparser.Error):
        return {}


def inspect_python_artifacts(files, read, add):
    """Report safe package-data and distribution declarations, not built files."""
    paths = [p for p in sorted(files) if PurePosixPath(p).name.lower() in
             ('manifest.in', 'pyproject.toml', 'setup.cfg')][:MAX_FILES]
    for path in paths:
        name = PurePosixPath(path).name.lower()
        if name == 'manifest.in':
            try:
                raw = read(path)
            except (OSError, KeyError, TypeError, ValueError, UnicodeError):
                continue
            if not isinstance(raw, str) or len(raw.encode('utf-8')) > MAX_BYTES:
                continue
            for line in raw.splitlines()[:MAX_ENTRIES * 4]:
                parts = line.split()
                if len(parts) < 2 or parts[0] not in _MANIFEST or len(parts) > 9:
                    continue
                if not all(_safe_path(value) for value in parts[1:]):
                    continue
                add('build', 'python_sdist_rule', parts[0], path,
                    'python.artifacts.manifest.' + parts[0], 'declared')
                for value in parts[1:MAX_ENTRIES + 1]:
                    add('structure', 'python_sdist_pattern', value, path,
                        'python.artifacts.manifest.pattern', 'declared')
            continue
        doc = _document(path, read)
        if name == 'setup.cfg':
            options = doc.get('options', {})
            if isinstance(options, dict):
                value = str(options.get('include_package_data', '')).lower()
                if value in ('true', 'false', '1', '0'):
                    add('build', 'python_include_package_data', value, path,
                        'python.artifacts.setuptools.include-package-data', 'declared')
            for section, values in doc.items():
                if section != 'options.package_data' or not isinstance(values, dict):
                    continue
                for package, patterns in list(values.items())[:MAX_ENTRIES]:
                    if package != '*' and not _SAFE_MODULE.fullmatch(package):
                        continue
                    for pattern in str(patterns).split()[:MAX_ENTRIES]:
                        if _safe_path(pattern):
                            add('structure', 'python_package_data_pattern', pattern, path,
                                'python.artifacts.setuptools.package-data', 'declared')
            continue
        tool = doc.get('tool', {})
        if not isinstance(tool, dict):
            continue
        setuptools = tool.get('setuptools', {})
        if isinstance(setuptools, dict):
            for config, section in (('package-data', 'python_package_data_pattern'),
                                    ('exclude-package-data', 'python_excluded_package_data')):
                payload = setuptools.get(config)
                if isinstance(payload, dict):
                    for pkg, patterns in list(payload.items())[:MAX_ENTRIES]:
                        if not isinstance(pkg, str) or (pkg != '*' and not _SAFE_MODULE.fullmatch(pkg)):
                            continue
                        if isinstance(patterns, list):
                            for pattern in patterns[:MAX_ENTRIES]:
                                if _safe_path(pattern):
                                    add('structure', section, pattern, path,
                                        'python.artifacts.setuptools.' + config, 'declared')
        hatch = tool.get('hatch', {})
        build = hatch.get('build', {}) if isinstance(hatch, dict) else {}
        if isinstance(build, dict):
            targets = build.get('targets', {})
            if isinstance(targets, dict):
                for target in ('wheel', 'sdist'):
                    setting = targets.get(target, {})
                    if not isinstance(setting, dict):
                        continue
                    add('build', 'python_hatch_target', target, path,
                        'python.artifacts.hatch.target', 'declared')
                    for key in ('include', 'exclude', 'only-include'):
                        values = setting.get(key)
                        if isinstance(values, list):
                            for value in values[:MAX_ENTRIES]:
                                if _safe_path(value):
                                    add('structure', 'python_hatch_' + key.replace('-', '_'),
                                        value, path, 'python.artifacts.hatch.' + key, 'declared')
        poetry = tool.get('poetry', {})
        if isinstance(poetry, dict):
            for entry in poetry.get('include', [])[:MAX_ENTRIES] if isinstance(poetry.get('include'), list) else []:
                value = entry if isinstance(entry, str) else entry.get('path') if isinstance(entry, dict) else None
                if _safe_path(value):
                    add('structure', 'python_poetry_include', value, path,
                        'python.artifacts.poetry.include', 'declared')
