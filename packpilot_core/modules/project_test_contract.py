"""Explicit, fingerprinted project-owned test commands for every supported project.

A project may opt in by providing ``packpilot-tests.json`` at its source root.
No shell interpolation, implicit script discovery or auto-execution happens here.
"""
import hashlib
import json
import os
import re
import sys
from pathlib import Path

from path_safety import resolve_existing

CONTRACT_NAME = 'packpilot-tests.json'
# Only these project-owned locations are eligible for an explicit test contract.
CONTRACT_DIRS = ('', 'installer', 'scripts', 'tools', 'dev', 'ci', 'tests', 'testing',
                 'qa', 'build', 'installer/scripts', 'installer/tools',
                 'installer/tests', 'scripts/tests', '.github/scripts')
_MAX_BYTES = 32 * 1024
_MAX_COMMANDS = 12
_ALLOWED_TOOLS = {'python', 'npm', 'dotnet', 'mvn', 'gradle', 'cargo', 'go', 'cmake', 'ctest'}
_RESERVED = {'-c', '-e', '--eval', '--exec'}


def _safe_relative(root: Path, raw: str) -> Path:
    if not isinstance(raw, str) or not raw or '\\' in raw or '\x00' in raw or ':' in raw:
        raise ValueError('Test sözleşmesinde güvensiz dosya yolu')
    relative = Path(raw)
    if relative.is_absolute() or any(segment in ('', '.', '..') for segment in raw.split('/')):
        raise ValueError('Test sözleşmesinde güvensiz dosya yolu')
    full = root / relative
    if full.is_symlink() or any(parent.is_symlink() or parent.is_junction() for parent in full.parents if parent != root.parent):
        raise ValueError('Test sözleşmesinde bağlantılı dosya yolu')
    if not full.is_file() or not resolve_existing(full).is_relative_to(root):
        raise ValueError('Test sözleşmesinde olmayan veya kaynak dışı dosya')
    return full


def _validate_command(root: Path, raw):
    if not isinstance(raw, list) or not 1 < len(raw) <= 32 or not all(isinstance(x, str) and x and len(x) <= 512 for x in raw):
        raise ValueError('Test sözleşmesinde geçersiz komut')
    tool, args = raw[0], raw[1:]
    if tool not in _ALLOWED_TOOLS:
        raise ValueError('Tanımlanmamış test yürütücüsü')
    if any(token in _RESERVED or any(char in token for char in ('\n', '\r', '\x00', '|', ';', '`', '$(', '&&', '||')) for token in args):
        raise ValueError('Test sözleşmesinde komut yorumlama işareti')
    tracked = []
    if tool == 'python':
        if args[:2] == ['-m', 'pytest']:
            pass
        elif args[:2] == ['-m', 'unittest']:
            pass
        elif args[0].endswith('.py') and not args[0].startswith('-'):
            # An explicit source-owned script, never arbitrary -c code.
            tracked.append(_safe_relative(root, args[0]))
        else:
            raise ValueError('Python için yalnızca test betiği, pytest veya unittest kullanılabilir')
    elif tool == 'npm':
        if args != ['test'] and not (len(args) == 2 and args[0] == 'run' and args[1].startswith('test')):
            raise ValueError('Yalnızca kayıtlı npm test betiği kullanılabilir')
        package = _safe_relative(root, 'package.json')
        try:
            scripts = json.loads(package.read_text(encoding='utf-8-sig'))['scripts']
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError('npm test betiği okunamadı') from exc
        script = 'test' if args == ['test'] else args[1]
        if not isinstance(scripts, dict) or not isinstance(scripts.get(script), str) or not scripts[script].strip():
            raise ValueError('npm test betiği tanımlı değil')
        tracked.append(package)
    else:
        canonical = {
            'dotnet': 'test', 'mvn': 'test', 'gradle': 'test',
            'cargo': 'test', 'go': 'test', 'cmake': '--build', 'ctest': '--preset',
        }
        if canonical[tool] not in args:
            raise ValueError('Yalnızca açık test/derleme denetimi komutu kullanılabilir')
    resolved = list(raw)
    if tool == 'python':
        project_python = root / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        # The project interpreter is used only when the declared venv exists.
        # No PATH search silently selects a different Python.
        resolved[0] = str(project_python) if project_python.is_file() and not project_python.is_symlink() else sys.executable
        if resolved[1:3] == ['-m', 'pytest'] and '-v' not in resolved and '--verbose' not in resolved:
            resolved.insert(3, '-v')
        if resolved[1:3] == ['-m', 'pytest'] and '-q' in resolved:
            raise ValueError('Testler sessiz modda çalıştırılamaz')
    return resolved, tracked


def _source_identity(root: Path):
    """Read declared identity without guessing from folder or executable names.

    Metadata is optional for ordinary test-only projects. When available, the
    declared name is used for the optional human-readable contract label and
    the declared id can reject a different selected application.
    """
    for filename in ('packpilot-package.json', 'pilotage-package.json', 'package.json', 'metadata/PACKAGE_INFO.json', 'PACKAGE_INFO.json'):
        path = root / filename
        if not path.is_file():
            continue
        checked = _safe_relative(root, filename)
        if checked.stat().st_size > _MAX_BYTES:
            raise ValueError('Uygulama kimlik dosyası çok büyük')
        try:
            value = json.loads(checked.read_text(encoding='utf-8-sig'))
        except (ValueError, UnicodeError) as exc:
            raise ValueError('Uygulama kimlik dosyası okunamadı') from exc
        if not isinstance(value, dict):
            raise ValueError('Uygulama kimlik dosyası geçersiz')
        name = value.get('productName') or value.get('name')
        app_id = value.get('app_id') or value.get('appId')
        if name is not None and (not isinstance(name, str) or not name.strip()):
            raise ValueError('Uygulama görünen adı geçersiz')
        if app_id is not None and (not isinstance(app_id, str) or not app_id.strip()):
            raise ValueError('Uygulama kimliği geçersiz')
        if name or app_id:
            return name, app_id
    return None, None


def discover(source: Path, app: str):
    """Return a declared recipe, or None when the project has no opt-in."""
    root = resolve_existing(source)
    candidates = []
    for folder in CONTRACT_DIRS:
        relative = (folder + '/' if folder else '') + CONTRACT_NAME
        candidate = root / relative
        if candidate.exists() or candidate.is_symlink():
            candidates.append(_safe_relative(root, relative))
    if not candidates:
        return None
    if len(candidates) != 1:
        raise ValueError('Birden fazla proje test sözleşmesi bulundu: ' +
                         ', '.join(path.relative_to(root).as_posix() for path in candidates))
    contract = candidates[0]
    if contract.stat().st_size > _MAX_BYTES:
        raise ValueError('Test sözleşmesi çok büyük')
    try:
        spec = json.loads(contract.read_text(encoding='utf-8-sig'))
    except (ValueError, UnicodeError) as exc:
        raise ValueError('Test sözleşmesi okunamadı') from exc
    if (not isinstance(spec, dict) or not {'schema', 'commands', 'inputs'} <= set(spec)
            or set(spec) - {'schema', 'app', 'commands', 'inputs'} or spec['schema'] != 1):
        raise ValueError('Test sözleşmesi şeması uyuşmuyor')
    visible_name, source_app_id = _source_identity(root)
    # `app` is an optional *visible name*, never the release/update identity.
    # A legacy unlabelled project may supply the selected name as its label.
    contract_name = spec.get('app')
    if contract_name is not None:
        if (not isinstance(contract_name, str) or not contract_name.strip()
                or contract_name != (visible_name or app)):
            raise ValueError('Test sözleşmesi uygulama adı uyuşmuyor')
    # Generic preflights have no selected registration; do not pretend their
    # placeholder is an application ID. Concrete selections must not silently
    # override a source's declared unique identity.
    if source_app_id and app not in (source_app_id, 'generic-project'):
        raise ValueError('Test kaynağı seçilen uygulama kimliğiyle uyuşmuyor')
    commands = spec['commands']
    inputs = spec['inputs']
    if not isinstance(commands, list) or not 1 <= len(commands) <= _MAX_COMMANDS:
        raise ValueError('Test sözleşmesinde komut sayısı geçersiz')
    if not isinstance(inputs, list) or not inputs or len(inputs) > 256 or len(inputs) != len(set(map(str, inputs))):
        raise ValueError('Test sözleşmesinde giriş dosyaları geçersiz')
    referenced = [contract]
    selected = []
    for command in commands:
        argv, tracked = _validate_command(root, command)
        selected.append(argv)
        referenced.extend(tracked)
    referenced.extend(_safe_relative(root, path) for path in inputs)
    # Hash the entire existing Python test tree and conventional test config,
    # so an omitted test cannot silently disappear from the signed evidence.
    for suite in ('tests', 'update_tests'):
        folder = root / suite
        if folder.is_dir():
            for path in folder.rglob('*.py'):
                referenced.append(_safe_relative(root, path.relative_to(root).as_posix()))
    for name in ('pytest.ini', 'pyproject.toml', 'setup.cfg', 'conftest.py', 'tests/conftest.py'):
        if (root / name).is_file():
            referenced.append(_safe_relative(root, name))
    fingerprints = {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
                    for path in sorted(set(referenced))}
    return {'mode': 'project-declared-tests', 'commands': selected, 'fingerprints': fingerprints}
