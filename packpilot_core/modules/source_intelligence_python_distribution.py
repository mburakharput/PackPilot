"""Read-only, bounded Python distribution and release declarations.

These are project-wide facts, not evidence that a particular GUI/web framework
implements publication, signing, installation, or updating. No scripts run and
no potentially sensitive arbitrary values are copied into evidence.
"""
from __future__ import annotations

import configparser
from pathlib import PurePosixPath
import re
import tomllib
from urllib.parse import urlsplit

MAX_FILES = 48
MAX_BYTES = 128 * 1024
MAX_ENTRIES = 24
_NAME = re.compile(r'^[A-Za-z][A-Za-z0-9_.-]{0,127}$')
_VERSION = re.compile(r'^[0-9][A-Za-z0-9.!+_-]{0,79}$')
_URL_SCHEMES = {'https', 'http'}
# PEP 621 entry-point declarations are static module references, never commands.
_ENTRY_TARGET = re.compile(r'^[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*:[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*$')
_ENTRY_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$')


def _document(path, read):
    try:
        value = read(path)
        if isinstance(value, dict):
            return value
        if not isinstance(value, str) or len(value.encode('utf-8')) > MAX_BYTES:
            return {}
        if path.lower().endswith('.toml'):
            return tomllib.loads(value)
        parser = configparser.ConfigParser(interpolation=None, strict=True)
        parser.read_string(value)
        return {name: dict(parser.items(name)) for name in parser.sections()}
    except (KeyError, OSError, TypeError, ValueError, UnicodeError, configparser.Error):
        return {}


def _text(value, length=160):
    return isinstance(value, str) and 0 < len(value.strip()) <= length and not any(
        c in value for c in ('\x00', '\n', '\r'))


def _public_url(value):
    """Do not copy URL credentials, query tokens, fragments, or local paths."""
    if not _text(value, 512):
        return None
    try:
        uri = urlsplit(value)
        if (uri.scheme.lower() not in _URL_SCHEMES or not uri.hostname or
                uri.username or uri.password or uri.query or uri.fragment or
                len(uri.netloc) > 180 or uri.hostname in ('localhost', '127.0.0.1')):
            return None
        if not re.fullmatch(r'[a-zA-Z0-9.:-]+', uri.netloc):
            return None
        if uri.path and not re.fullmatch(r'/[a-zA-Z0-9_./~%-]{0,200}', uri.path):
            return None
        if '..' in uri.path.split('/'):
            return None
        return uri.geturl()
    except ValueError:
        return None


def _entry_points(entries, *, path, kind, add):
    """Report validated static console/GUI declarations without importing them."""
    if not isinstance(entries, dict):
        return
    for name, target in sorted(((n, t) for n, t in entries.items() if isinstance(n, str)), key=lambda pair: pair[0])[:MAX_ENTRIES]:
        if (not isinstance(name, str) or not _ENTRY_NAME.fullmatch(name) or
                not isinstance(target, str) or not _ENTRY_TARGET.fullmatch(target)):
            continue
        add('build', 'python_' + kind + '_script', name,
            path, 'python.distribution.' + kind + '-script', 'declared')


def inspect_python_distribution(files, read, add):
    """Extract safe project-level package/build/release declarations."""
    configs = [path for path in sorted(files) if PurePosixPath(path).name.lower()
               in ('pyproject.toml', 'setup.cfg')][:MAX_FILES]
    for path in configs:
        doc = _document(path, read)
        if not isinstance(doc, dict):
            continue
        is_toml = path.lower().endswith('.toml')
        metadata = doc.get('project', {}) if is_toml else doc.get('metadata', {})
        if not isinstance(metadata, dict):
            metadata = {}
        # Package name is a technical identifier; never overwrite productName.
        package_name = metadata.get('name')
        if _text(package_name, 128) and _NAME.fullmatch(package_name):
            add('architecture', 'python_distribution_name', package_name, path,
                'python.distribution.name', 'declared')
        version = metadata.get('version')
        if _text(version, 80) and _VERSION.fullmatch(version):
            add('architecture', 'python_distribution_version', version, path,
                'python.distribution.version', 'declared')
        # The existence of a license declaration matters. Never copy arbitrary
        # license text or local file contents into metadata reports.
        if metadata.get('license') is not None or metadata.get('license-files') is not None:
            add('structure', 'python_license_declaration', path, path,
                'python.distribution.license', 'candidate')
        if is_toml:
            _entry_points(metadata.get('scripts'), path=path, kind='console', add=add)
            _entry_points(metadata.get('gui-scripts'), path=path, kind='gui', add=add)
            # Generic plugin entry points are intentionally not treated as executable
            # launchers; reporting their presence does not authorize execution.
            links = metadata.get('urls')
            if isinstance(links, dict):
                for label, url in list(links.items())[:MAX_ENTRIES]:
                    if _text(label, 40) and re.fullmatch('[a-zA-Z0-9 _-]{1,40}', label):
                        safe_url = _public_url(url)
                        if safe_url:
                            add('source', 'python_project_link_' + label.lower().replace(' ', '_'),
                                safe_url, path, 'python.distribution.urls', 'declared')
            build = doc.get('build-system')
            if isinstance(build, dict):
                backend = build.get('build-backend')
                if _text(backend, 128) and re.fullmatch(r'[a-zA-Z_][\w.:-]{0,127}', backend):
                    add('build', 'python_build_backend', backend, path,
                        'python.distribution.build-backend', 'declared')
                reqs = build.get('requires')
                if isinstance(reqs, list):
                    for req in reqs[:MAX_ENTRIES]:
                        if _text(req, 100) and re.fullmatch(r'[A-Za-z0-9_.!+~=<>;,\[\] -]{1,100}', req):
                            add('dependencies', 'python_build_requirement', req, path,
                                'python.distribution.build-requires', 'declared')
        else:
            legacy_entries = doc.get('options.entry_points', {})
            if isinstance(legacy_entries, dict):
                for section, kind in (('console_scripts', 'console'), ('gui_scripts', 'gui')):
                    declarations = {}
                    value = legacy_entries.get(section)
                    if isinstance(value, str):
                        for line in value.splitlines()[:MAX_ENTRIES]:
                            if '=' in line:
                                name, target = line.split('=', 1)
                                declarations[name.strip()] = target.strip()
                    _entry_points(declarations, path=path, kind=kind, add=add)
            url = _public_url(metadata.get('url'))
            if url:
                add('source', 'python_project_homepage', url, path,
                    'python.distribution.url', 'declared')
            options = doc.get('options', {})
            if isinstance(options, dict):
                for key in ('python_requires', 'zip_safe', 'include_package_data'):
                    value = options.get(key)
                    if _text(value, 100) and re.fullmatch(r'[A-Za-z0-9.,!=<>~+_* -]{1,100}', value):
                        add('build', 'python_setuptools_' + key, value, path,
                            'python.distribution.setuptools.' + key, 'declared')
        # Classifiers are *declared intent* rather than runtime proof.
        classifiers = metadata.get('classifiers', [])
        if isinstance(classifiers, str):
            classifiers = classifiers.splitlines()
        if isinstance(classifiers, list):
            for classifier in classifiers[:MAX_ENTRIES]:
                if _text(classifier, 110) and classifier.startswith(('Programming Language :: Python ::',
                                                                     'Operating System ::',
                                                                     'License ::')):
                    add('architecture', 'python_distribution_classifier', classifier,
                        path, 'python.distribution.classifier', 'declared')
