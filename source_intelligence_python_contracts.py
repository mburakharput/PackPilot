"""Bounded AST and pytest declarations; never import analyzed Python modules."""
import ast
import configparser
from pathlib import PurePosixPath
import re
from urllib.parse import urlsplit

METADATA = {'APP_NAME': 'python_app_name', 'APP_TITLE': 'python_app_name', '__appname__': 'python_app_name',
    'APP_VERSION': 'python_app_version', '__version__': 'python_app_version',
    '__author__': 'python_app_publisher', 'APP_PUBLISHER': 'python_app_publisher', '__url__': 'python_project_url'}
QT = {'PySide6': 'pyside6', 'PyQt6': 'pyqt6', 'PyQt5': 'pyqt5'}
TEST_CLIENTS = {'fastapi.testclient': 'fastapi', 'django.test': 'django', 'flask.testing': 'flask',
                'streamlit.testing.v1': 'streamlit', 'kivy.tests.common': 'kivy'}
EXCLUDED = {'vendor', '_vendor', 'node_modules', '.venv', 'venv', '__pycache__', 'dist', 'build'}


def inspect_python_contracts(files, get, add):
    candidates = [path for path in sorted(files) if path.endswith('.py')
                  and not any(part in EXCLUDED for part in PurePosixPath(path).parts)][:100]
    for path in candidates:
        raw = get(path)
        if not isinstance(raw, str) or len(raw) > 128*1024:
            continue
        try:
            tree = ast.parse(raw)
            nodes = list(ast.walk(tree))
        except (SyntaxError, ValueError, RecursionError):
            continue
        if len(nodes) > 20000:
            continue
        imports = {node.module for node in nodes if isinstance(node, ast.ImportFrom) and node.module}
        imports.update(alias.name for node in nodes if isinstance(node, ast.Import) for alias in node.names)
        is_test = PurePosixPath(path).name.startswith('test_') or 'tests' in PurePosixPath(path).parts
        for node in tree.body if not is_test else ():
            target = node.targets[0] if isinstance(node, ast.Assign) and len(node.targets) == 1 else node.target if isinstance(node, ast.AnnAssign) else None
            if not isinstance(target, ast.Name) or target.id not in METADATA:
                continue
            field, value = METADATA[target.id], node.value
            if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
                add('rules', 'unresolved_metadata', target.id, path, 'python.contract.dynamic-metadata', 'candidate')
                continue
            value = value.value
            if not value or len(value) > 180 or not value.isprintable() or any(char in value for char in '<>'):
                continue
            if field == 'python_app_version' and not re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,3}(?:[-+][A-Za-z0-9.-]+)?', value):
                continue
            if field == 'python_project_url':
                try:
                    url = urlsplit(value)
                except ValueError:
                    continue
                if url.scheme not in ('https', 'http') or not url.hostname or url.username or url.password or url.query or url.fragment:
                    continue
            add('source' if field.endswith('_url') else 'identity', field, value, path, 'python.contract.' + target.id, 'declared')
        frameworks = {slug for package, slug in QT.items() if any(name == package or name.startswith(package + '.') for name in imports)}
        if len(frameworks) == 1 and not is_test:
            framework = next(iter(frameworks))
            mapping = {'setApplicationName': 'application_name', 'setApplicationVersion': 'application_version', 'setOrganizationName': 'application_publisher'}
            for node in nodes:
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in mapping
                        and len(node.args) == 1 and not node.keywords and isinstance(node.args[0], ast.Constant)
                        and isinstance(node.args[0].value, str)):
                    value = node.args[0].value
                    if value and len(value) <= 180 and value.isprintable():
                        add('identity', mapping[node.func.attr], value, path, framework + '.contract.' + node.func.attr, 'candidate')
        if is_test:
            for module in sorted(imports):
                for prefix, framework in TEST_CLIENTS.items():
                    if module == prefix or module.startswith(prefix + '.'):
                        add('quality', 'test_client_import', prefix, path, framework + '.contract.test-client', 'candidate')
                for package, framework in QT.items():
                    if module == package + '.QtTest':
                        add('quality', 'test_client_import', module, path, framework + '.contract.QtTest', 'candidate')
    for path in sorted(files):
        if PurePosixPath(path).name not in ('pyproject.toml', 'pytest.ini', 'setup.cfg'):
            continue
        document, options = get(path), {}
        if isinstance(document, dict):
            tool = document.get('tool')
            pytest = tool.get('pytest') if isinstance(tool, dict) else None
            options = pytest.get('ini_options', {}) if isinstance(pytest, dict) else {}
        elif isinstance(document, str):
            try:
                parser = configparser.ConfigParser(interpolation=None, strict=True)
                parser.read_string(document)
                section = 'tool:pytest' if parser.has_section('tool:pytest') else 'pytest'
                options = dict(parser[section]) if parser.has_section(section) else {}
            except configparser.Error:
                continue
        if isinstance(options, dict) and options.get('qt_api') in QT.values():
            framework = options['qt_api']
            add('quality', 'qt_api', framework, path, framework + '.contract.pytest.qt_api', 'declared')
