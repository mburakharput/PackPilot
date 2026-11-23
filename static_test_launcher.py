"""Conservative, NON-EXECUTING translation of simple Windows test launchers.

This is intentionally not a shell interpreter. Only literal, unconditional,
allowlisted commands are accepted. Everything else must use an explicit
packpilot-tests.json contract. Never invoke cmd.exe/powershell.exe here.
"""
import os
import re
import shlex
import sys
from pathlib import Path
from project_test_contract import _safe_relative

_SKIP = {'@echo off', 'echo off', 'setlocal', 'endlocal', 'exit /b %errorlevel%',
         'exit /b 0', 'exit 0', 'exit $lastexitcode', '$erroractionpreference = "stop"'}
_ALLOWED_SCRIPT_KEYS = {'test', 'typecheck', 'type-check', 'check-types', 'lint:types', 'build'}


def _parse_command(line, root, script_dir):
    # Do not accept chaining, variable expansion, scripts, pipes, wildcards,
    # redirection, or inline expression expansion.
    if any(token in line for token in ('&&', '||', '|', ';', '>', '<', '`', '$', '%', '&', '\n', '\r')):
        raise ValueError('Windows test betiğinde dinamik/koşullu komut')
    words = shlex.split(line, posix=True)
    if not words:
        return None
    if words[0].lower() in ('python', 'python.exe', 'py'):
        if words[0].lower() == 'py':
            raise ValueError('Python sürümü belirsiz: py başlatıcısı')
        if words[1:3] == ['-m', 'pytest'] and len(words) > 3:
            allowed_options = {'-v', '--verbose', '-x', '--disable-warnings', '-s', '-q', '--tb=short'}
            selected = []
            count = 0
            for arg in words[3:]:
                if arg in allowed_options or (arg.startswith('--maxfail=') and arg[10:].isdigit()):
                    selected.append(arg)
                    continue
                if arg.startswith('-') or '*' in arg or '?' in arg:
                    raise ValueError('Test seçeneği veya joker ifade doğrulanamadı: ' + arg)
                relative = (script_dir / arg).relative_to(root).as_posix()
                if arg.endswith('.py'):
                    _safe_relative(root, relative)
                else:
                    _safe_test_dir(root, relative)
                selected.append(relative)
                count += 1
            if not count:
                raise ValueError('Pytest test hedefi bulunamadı')
            return [os.path.normcase(sys.executable), '-m', 'pytest', *selected]
        if words[1:3] == ['-m', 'unittest'] and len(words) > 3:
            if words[3] != 'discover':
                raise ValueError('Yalnızca unittest discover desteklenir')
            selected = list(words[3:])
            # unittest discover defaults to current working directory (root);
            # resolve a nested launcher's -s/-t scope to avoid test omission.
            for flag in ('-s', '--start-directory', '-t', '--top-level-directory'):
                if flag in selected:
                    i = selected.index(flag)
                    if i + 1 >= len(selected):
                        raise ValueError('Unittest keşif klasörü eksik')
                    relative = (script_dir / selected[i + 1]).relative_to(root).as_posix()
                    _safe_test_dir(root, relative)
                    selected[i + 1] = relative
            if script_dir != root and not any(flag in selected for flag in ('-s', '--start-directory')):
                raise ValueError('İç içe unittest başlatıcısında açık -s test klasörü gerekli')
            if not any(flag in selected for flag in ('-s', '--start-directory')):
                raise ValueError('Unittest discover için açık -s test klasörü gerekli')
            return [os.path.normcase(sys.executable), '-m', 'unittest', *selected]
        if len(words) == 2 and words[1].endswith('.py'):
            script = _safe_relative(root, (script_dir / words[1]).relative_to(root).as_posix())
            content = script.read_text(encoding='utf-8-sig', errors='replace')[:131072]
            if not all(t in content for t in ('unittest', 'discover', 'subprocess')):
                raise ValueError('Python regresyon betiği doğrulanamadı')
            return [os.path.normcase(sys.executable), script.relative_to(root).as_posix()]
        raise ValueError('Windows betiğinde tanınmayan Python komutu')
    tool = words[0].lower()
    if tool in ('npm', 'npm.cmd', 'pnpm', 'pnpm.cmd', 'yarn', 'yarn.cmd', 'bun', 'bun.exe'):
        if not (len(words) in (2, 3) and (words[1] == 'test' or
                (words[1] in ('run', 'run-script') and len(words) == 3 and words[2] in _ALLOWED_SCRIPT_KEYS))):
            raise ValueError('Windows betiğinde tanınmayan paket yöneticisi komutu')
        import json
        package = _safe_relative(root, (script_dir / 'package.json').relative_to(root).as_posix())
        scripts = json.loads(package.read_text(encoding='utf-8-sig')).get('scripts', {})
        key = 'test' if len(words) == 2 else words[2]
        if not isinstance(scripts, dict) or not isinstance(scripts.get(key), str) or not scripts[key].strip():
            raise ValueError('Test betiğinde kullanılacak package.json komutu bulunamadı: ' + key)
        if script_dir != root:
            rel = script_dir.relative_to(root).as_posix()
            if tool in ('npm', 'npm.cmd'):
                return [words[0], '--prefix', rel, *words[1:]]
            if tool in ('pnpm', 'pnpm.cmd'):
                return [words[0], '--dir', rel, *words[1:]]
            if tool in ('yarn', 'yarn.cmd', 'bun', 'bun.exe'):
                return [words[0], '--cwd', rel, *words[1:]]
        return words
    raise ValueError('Windows betiğinde doğrulanamayan komut')


def _safe_test_dir(root, raw):
    if raw.startswith('-'):
        return
    path = root / raw
    if not path.is_dir() or path.is_symlink() or path.is_junction() or not path.resolve().is_relative_to(root):
        raise ValueError('Test klasörü kaynak dışında veya bulunamadı: ' + raw)


def discover(source, inventory):
    """Return a full command plan for a single plainly readable shell runner."""
    wrappers = [path for path in inventory if path.suffix.casefold() in ('.cmd', '.bat', '.ps1')]
    if not wrappers:
        return None
    if len(wrappers) != 1:
        raise ValueError('Birden fazla Windows test başlatıcısı var; açık sözleşme gerekli')
    script = wrappers[0]
    commands = []
    for raw in script.read_text(encoding='utf-8-sig', errors='replace').splitlines():
        line = raw.strip()
        if not line or line.casefold() in _SKIP or line.startswith(('::', '#', 'rem ', 'REM ')):
            continue
        if line.casefold().startswith(('if ', 'for ', 'foreach ', 'call ', 'cd ', 'pushd ', 'popd ', 'set ', 'start ',
                                        'try ', 'catch ', 'function ', '.', '& ')):
            raise ValueError('Windows betiğinde karmaşık akış var; açık test sözleşmesi gerekli')
        try:
            commands.append(_parse_command(line, source, script.parent))
        except ValueError as exc:
            raise ValueError('Özel tam test başlatıcısı doğrulanamadı: ' + str(exc)) from exc
    if not commands or len(commands) > 32:
        raise ValueError('Windows test betiği boş veya çok uzun')
    # Resolve package manager environment before the first Node quality gate.
    # Never install from an unlocked package or silently switch managers.
    from test_recipes import _node_native_test_recipe
    prepared = set()
    expanded = []
    for command in commands:
        tool = Path(command[0]).name.casefold()
        if tool in {'npm', 'npm.cmd', 'pnpm', 'pnpm.cmd', 'yarn', 'yarn.cmd', 'bun', 'bun.exe'}:
            relative = None
            for flag in ('--prefix', '--dir', '--cwd'):
                if flag in command:
                    relative = command[command.index(flag) + 1]
                    break
            parent = source / relative if relative else source
            package = parent / 'package.json'
            scripts = __import__('json').loads(package.read_text(encoding='utf-8-sig')).get('scripts', {})
            mode, native, _ = _node_native_test_recipe(parent, package, scripts)
            expected = ('npm' if mode == 'npm' else mode.removeprefix('node-').removesuffix('-tests'))
            if not tool.startswith(expected):
                raise ValueError('Windows test betiğinin paket yöneticisi kilit dosyasıyla uyuşmuyor')
            if parent not in prepared:
                if len(native) < 2:
                    raise ValueError('Windows test zincirinde kilitli Node bağımlılık tarifi gerekli')
                if parent == source:
                    expanded.extend(native[:-1])
                else:
                    # Keep the project root as working dir for every command.
                    prefix = command[:command.index('--prefix') + 2] if '--prefix' in command else command[:command.index('--dir') + 2] if '--dir' in command else command[:command.index('--cwd') + 2]
                    expanded.append(prefix + (['ci'] if expected == 'npm' else ['install', '--frozen-lockfile']))
                prepared.add(parent)
        expanded.append(command)
    commands = expanded
    # A shell file isn't executed; every command is dispatched directly. Its
    # bytes are tracked so a changed launcher invalidates previous evidence.
    files = [script]
    for parent in (source, script.parent):
        for name in ('package.json', 'package-lock.json', 'pnpm-lock.yaml', 'yarn.lock', 'bun.lock', 'bun.lockb'):
            path = parent / name
            if path.is_file() and not path.is_symlink():
                files.append(path)
    # The launcher covers test entry points; track their JS/TS implementation
    # too, so source edits invalidate prior successful test evidence.
    for parent in (source, script.parent):
        for dirname in ('src', 'test', 'tests'):
            folder = parent / dirname
            if folder.is_dir() and not folder.is_symlink() and not folder.is_junction():
                for path in folder.rglob('*'):
                    if (path.is_file() and not path.is_symlink() and not path.is_junction()
                            and path.suffix.lower() in ('.js', '.jsx', '.ts', '.tsx')
                            and not any(part in {'node_modules', '.git', 'build', 'dist'} for part in path.relative_to(source).parts)):
                        files.append(path)
    return 'verified-windows-test-chain', commands, files
