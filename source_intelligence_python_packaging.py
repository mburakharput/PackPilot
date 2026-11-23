"""Bounded static Python packager declarations. Never evaluate source commands."""
from __future__ import annotations

import configparser
from pathlib import PurePosixPath
import re
import tomllib

MAX_TEXT = 128 * 1024
MAX_FILES = 48
SAFE_OPTION = re.compile(r'^--(?:standalone|onefile|follow-imports|enable-plugin|windows-icon-from-ico|output-filename|output-dir|include-data-dir|include-data-files|company-name|product-name|file-version|product-version)(?:=|$)')


def _read_map(path, read):
    content = read(path)
    if isinstance(content, dict):
        return content
    if not isinstance(content, str) or len(content.encode('utf-8')) > MAX_TEXT:
        return {}
    try:
        if path.lower().endswith('.toml'):
            return tomllib.loads(content)
        if path.lower().endswith('.cfg'):
            config = configparser.ConfigParser(interpolation=None, strict=True)
            config.read_string(content)
            return {section: dict(config.items(section)) for section in config.sections()}
    except (ValueError, configparser.Error):
        pass
    return {}


def inspect_python_packaging(files, read, add):
    """Read explicit packager settings; discovery never authorizes execution."""
    relevant = [p for p in sorted(files) if PurePosixPath(p).name.lower() in
                ('pyproject.toml', 'cxfreeze.toml', 'briefcase.toml', 'setup.cfg')][:MAX_FILES]
    for path in relevant:
        doc = _read_map(path, read)
        tool = doc.get('tool') if isinstance(doc.get('tool'), dict) else {}
        flet = tool.get('flet')
        if isinstance(flet, dict):
            add('architecture', 'framework', 'Flet', path, 'flet.config', 'declared')
            if type(flet.get('build_number')) is int and flet['build_number'] >= 0:
                add('build', 'flet_build_number', flet['build_number'], path, 'flet.config.build_number', 'declared')
            application = flet.get('app')
            if isinstance(application, dict):
                for key in ('path', 'module'):
                    value = application.get(key)
                    if (isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_./-]{1,100}', value)
                            and not value.startswith('/') and '..' not in PurePosixPath(value).parts):
                        add('structure', 'flet_app_' + key, value, path, 'flet.config.app.' + key, 'declared')
        briefcase = tool.get('briefcase', {}) if isinstance(tool, dict) else {}
        if PurePosixPath(path).name.lower() == 'briefcase.toml':
            briefcase = doc.get('briefcase', doc.get('tool', {}).get('briefcase', {}))
        if isinstance(briefcase, dict):
            for app_key, app in (briefcase.get('app') or {}).items() if isinstance(briefcase.get('app'), dict) else []:
                if not isinstance(app, dict):
                    continue
                add('architecture', 'briefcase_app', app_key, path, 'briefcase.app', 'declared')
                for key in ('version', 'author'):
                    value = app.get(key) or briefcase.get(key)
                    if isinstance(value, str) and value.strip():
                        add('architecture', 'briefcase_' + key, value, path, 'briefcase.app.' + key, 'declared')
                for key in ('formal_name', 'version', 'bundle', 'description', 'sources'):
                    value = app.get(key)
                    if isinstance(value, str) and value.strip():
                        add('architecture' if key != 'sources' else 'structure', 'briefcase_' + key,
                            value, path, 'briefcase.app.' + key, 'declared')
                for key in ('sources', 'requires'):
                    values = app.get(key)
                    if isinstance(values, list):
                        for value in values[:24]:
                            if (isinstance(value, str)
                                    and re.fullmatch(r'[A-Za-z0-9_./+<>=!~\[\], -]{1,160}', value)
                                    and '..' not in PurePosixPath(value).parts and not value.startswith('/')):
                                add('structure' if key == 'sources' else 'dependencies',
                                    'briefcase_' + key, value, path, 'briefcase.app.' + key, 'declared')
                icon = app.get('icon')
                if isinstance(icon, str) and not any(token in icon for token in ('..', '\\', ':', '{', '}')):
                    for suffix in ('', '.ico', '.png', '.icns'):
                        relative = PurePosixPath(path).parent / (icon + suffix)
                        if not relative.is_absolute() and relative.as_posix() in files:
                            add('visuals', 'briefcase_icon', relative.as_posix(), path, 'briefcase.app.icon', 'declared')
                for platform in ('windows', 'macOS', 'linux', 'android', 'iOS'):
                    if isinstance(app.get(platform), dict):
                        add('build', 'briefcase_target', platform, path, 'briefcase.target', 'declared')
        cx = doc.get('tool', {}).get('cxfreeze') if isinstance(doc.get('tool'), dict) else None
        if not isinstance(cx, dict):
            cx = doc.get('build_exe') if isinstance(doc.get('build_exe'), dict) else None
        if not isinstance(cx, dict) and PurePosixPath(path).name.lower() == 'cxfreeze.toml':
            cx = doc.get('build_exe') if isinstance(doc.get('build_exe'), dict) else doc.get('cxfreeze')
        if isinstance(cx, dict):
            for key in ('build_exe', 'include_files', 'packages', 'includes', 'excludes'):
                value = cx.get(key)
                if isinstance(value, str):
                    add('build', 'cx_freeze_' + key, value, path, 'cxfreeze.' + key, 'declared')
                elif isinstance(value, list):
                    for item in value[:24]:
                        if isinstance(item, str):
                            add('build', 'cx_freeze_' + key, item, path, 'cxfreeze.' + key, 'declared')
        # Nuitka supports directives in Python comments. Parse only a small
        # allowlist and never interpret conditions or command substitutions.
    source_candidates = [p for p in sorted(files) if p.lower().endswith('.py') and
                         PurePosixPath(p).name.lower() in ('main.py', 'app.py', '__main__.py', 'run.py')][:MAX_FILES]
    for path in source_candidates:
        body = read(path)
        if not isinstance(body, str) or len(body.encode('utf-8')) > MAX_TEXT:
            continue
        for line in body.splitlines()[:600]:
            match = re.match(r'^\s*#\s*nuitka-project:\s*(--[^\s]+)\s*$', line)
            if match and SAFE_OPTION.match(match.group(1)) and '{' not in match.group(1):
                add('build', 'nuitka_option', match.group(1), path, 'nuitka.project-comment', 'declared')
