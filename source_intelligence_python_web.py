"""Static, bounded discovery for Python web frameworks.

Never imports applications, evaluates decorators or executes source scripts. All
observations are non-authoritative candidate/declaration evidence.
"""
from __future__ import annotations

import ast
from pathlib import PurePosixPath
import re

FRAMEWORKS = frozenset({'fastapi', 'django', 'flask', 'streamlit'})
MAX_FILES = 48
MAX_BYTES = 128 * 1024
MAX_NODES = 6000


def _read(path, read):
    try:
        data = read(path)
    except (OSError, ValueError, TypeError, KeyError, UnicodeError):
        return None
    if not isinstance(data, str) or len(data.encode('utf-8')) > MAX_BYTES:
        return None
    return data


def _literal(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (str, int, bool)):
        val = str(node.value)
        return val if 0 < len(val) <= 200 else None
    return None


def _root(node):
    while isinstance(node, ast.Attribute):
        node = node.value
    return node.id if isinstance(node, ast.Name) else None


def _name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ''


def _imports(tree):
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split('.')[0].lower() for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module.split('.')[0].lower())
    return modules


def inspect_python_web(files, read, add, declared):
    """Emit framework-scoped evidence only when a framework was declared.

    The framework subset is derived from package declarations in the caller;
    filename-only false positives do not activate source scans.
    """
    active = set(declared) & FRAMEWORKS
    if not active:
        return
    candidates = []
    for path in sorted(files):
        p = PurePosixPath(path)
        base = p.name.lower()
        if base.endswith('.py') and (base in {
                'main.py', 'app.py', 'server.py', 'api.py', 'asgi.py',
                'wsgi.py', 'settings.py', 'urls.py', 'manage.py', 'streamlit_app.py'}
                or base.endswith(('_api.py', '_routes.py', '_settings.py'))):
            candidates.append(path)
    for path in candidates[:MAX_FILES]:
        body = _read(path, read)
        if body is None:
            continue
        try:
            tree = ast.parse(body, filename=path)
        except (SyntaxError, ValueError, RecursionError):
            continue
        nodes = list(ast.walk(tree))
        if len(nodes) > MAX_NODES:
            continue
        imported = _imports(tree) & active
        # Django settings modules conventionally do not import django.
        if 'django' in active and PurePosixPath(path).name.lower() in ('settings.py', 'urls.py', 'asgi.py', 'wsgi.py', 'manage.py'):
            imported.add('django')
        for framework in sorted(imported):
            add('architecture', 'web_framework_import', framework, path,
                framework + '.ast.import', 'candidate')
        for node in nodes:
            if isinstance(node, ast.Assign) and 'django' in imported and path.endswith('settings.py'):
                for target in node.targets:
                    if not isinstance(target, ast.Name):
                        continue
                    if target.id in ('ROOT_URLCONF', 'WSGI_APPLICATION', 'ASGI_APPLICATION', 'LANGUAGE_CODE', 'TIME_ZONE'):
                        value = _literal(node.value)
                        if value:
                            add('architecture', 'django_' + target.id.lower(), value, path,
                                'django.settings.literal', 'declared')
                    # Report only public security/deployment switches, never
                    # SECRET_KEY, passwords, signing tokens or their values.
                    # Expressions such as env.bool(...) remain unresolved.
                    if target.id in ('DEBUG', 'SECURE_SSL_REDIRECT',
                                     'SESSION_COOKIE_SECURE', 'CSRF_COOKIE_SECURE',
                                     'SECURE_HSTS_PRELOAD', 'SECURE_HSTS_INCLUDE_SUBDOMAINS'):
                        if isinstance(node.value, ast.Constant) and type(node.value.value) is bool:
                            add('security', 'django_' + target.id.lower(),
                                str(node.value.value).lower(), path,
                                'django.settings.security_switch', 'declared')
                    if target.id in ('STATIC_ROOT', 'STATIC_URL', 'MEDIA_ROOT',
                                     'MEDIA_URL'):
                        value = _literal(node.value)
                        if value:
                            add('structure', 'django_' + target.id.lower(), value,
                                path, 'django.settings.static_path', 'declared')
                    if target.id in ('INSTALLED_APPS', 'MIDDLEWARE', 'ALLOWED_HOSTS') and isinstance(node.value, (ast.List, ast.Tuple)):
                        for item in node.value.elts[:32]:
                            value = _literal(item)
                            if value:
                                key = ('django_installed_app' if target.id == 'INSTALLED_APPS'
                                       else 'django_middleware' if target.id == 'MIDDLEWARE' else 'django_allowed_host')
                                group = 'dependencies' if target.id == 'INSTALLED_APPS' else 'architecture'
                                add(group, key, value, path, 'django.settings.' + target.id.lower(), 'declared')
            if not isinstance(node, ast.Call):
                continue
            callname = _name(node.func)
            root = _root(node.func)
            if 'fastapi' in imported and callname in ('FastAPI', 'APIRouter'):
                kind = 'fastapi_app' if callname == 'FastAPI' else 'fastapi_router'
                add('architecture', kind, path, path, 'fastapi.ast.constructor', 'candidate')
                for keyword in node.keywords:
                    if keyword.arg in ('title', 'version', 'description', 'docs_url', 'openapi_url'):
                        value = _literal(keyword.value)
                        if value:
                            add('architecture', 'fastapi_' + keyword.arg, value, path,
                                'fastapi.ast.argument', 'declared')
            if 'fastapi' in imported and callname == 'add_middleware':
                # A middleware class is a hint, not evidence that the server
                # was launched with that middleware configuration.
                if node.args and _name(node.args[0]) == 'CORSMiddleware':
                    add('security', 'fastapi_cors_middleware', 'declared', path,
                        'fastapi.ast.cors_middleware', 'candidate')
            if 'flask' in imported and callname in ('Flask', 'Blueprint'):
                add('architecture', 'flask_' + callname.lower(), path, path,
                    'flask.ast.constructor', 'candidate')
                if callname == 'Blueprint' and node.args:
                    val = _literal(node.args[0])
                    if val:
                        add('architecture', 'flask_blueprint_name', val, path,
                            'flask.ast.blueprint_name', 'declared')
            if ('flask' in imported and callname == 'from_mapping' and
                    isinstance(node.func, ast.Attribute) and
                    isinstance(node.func.value, ast.Attribute) and
                    node.func.value.attr == 'config'):
                # Do not expose SECRET_KEY or any other arbitrary app config.
                for kw in node.keywords:
                    if kw.arg in ('DEBUG', 'TESTING', 'SESSION_COOKIE_SECURE',
                                  'SESSION_COOKIE_HTTPONLY', 'SESSION_COOKIE_SAMESITE'):
                        if isinstance(kw.value, ast.Constant) and type(kw.value.value) in (bool, str):
                            val = kw.value.value
                            if type(val) is bool or (kw.arg == 'SESSION_COOKIE_SAMESITE' and val in ('Lax', 'Strict', 'None')):
                                add('security', 'flask_' + kw.arg.lower(), str(val).lower(),
                                    path, 'flask.ast.security_switch', 'declared')
            if 'streamlit' in imported and callname in ('set_page_config', 'title') and root in ('st', 'streamlit'):
                label = 'page_title' if callname == 'set_page_config' else 'page_heading'
                for kw in node.keywords if callname == 'set_page_config' else ():
                    if kw.arg == 'page_title':
                        val = _literal(kw.value)
                        if val:
                            add('architecture', 'streamlit_page_title', val, path,
                                'streamlit.ast.page_config', 'declared')
                if node.args:
                    val = _literal(node.args[0])
                    if val:
                        add('architecture', 'streamlit_' + label, val, path,
                            'streamlit.ast.literal', 'candidate')
            if 'streamlit' in imported and callname == 'set_page_config' and root in ('st', 'streamlit'):
                for kw in node.keywords:
                    if kw.arg == 'page_icon':
                        val = _literal(kw.value)
                        if val and not re.match(r'^[a-z]+://', val, re.I) and not val.startswith(('/', '\\')) and '..' not in PurePosixPath(val).parts and ':' not in val:
                            add('visuals', 'streamlit_page_icon_candidate', val, path,
                                'streamlit.ast.page_icon', 'candidate')
    if 'streamlit' in active:
        for path in sorted(files):
            if PurePosixPath(path).name == 'config.toml' and '.streamlit/' in ('/' + path):
                body = _read(path, read)
                if body is None:
                    continue
                try:
                    import tomllib
                    doc = tomllib.loads(body)
                except (ValueError, TypeError):
                    continue
                # Project secrets are never read; their existence is a
                # warning for packaging, not authorization to include them.
                for section in ('server', 'browser', 'theme'):
                    values = doc.get(section)
                    if not isinstance(values, dict):
                        continue
                    if section == 'server':
                        for key in ('enableCORS', 'enableXsrfProtection'):
                            value = values.get(key)
                            if type(value) is bool:
                                add('security', 'streamlit_' + key.lower(),
                                    str(value).lower(), path,
                                    'streamlit.config.security_switch', 'declared')
                    for key in ('headless', 'port', 'address', 'primaryColor', 'base', 'serverAddress'):
                        if key in values and isinstance(values[key], (str, int, bool)):
                            add('architecture', 'streamlit_' + section + '_' + key,
                                str(values[key]), path, 'streamlit.config.' + section, 'declared')
