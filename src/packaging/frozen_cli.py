"""Strict local child-command dispatch for the installed PyInstaller executable."""
from pathlib import Path
import re
import runpy
from types import ModuleType
import sys


def _child_relative(value):
    """Accept only a root script or a script in an owned modular source group."""
    if not isinstance(value, str):
        return None
    if not re.fullmatch(
            r'(?:src/(?:ui|runner|release|github|signing|packaging)/)?[A-Za-z][A-Za-z0-9_]*\.py',
            value):
        return None
    if value.rsplit('/', 1)[-1].casefold() in {'main.py', 'frozen_cli.py', 'frozen_bootstrap.py'}:
        return None
    return value


def adapt_child_command(command, *, frozen, executable, root):
    """Keep source-mode commands unchanged; dispatch bundled CLI modules in frozen mode."""
    command = list(command)
    if not frozen or len(command) < 2 or Path(command[0]) != Path(executable):
        return command
    script = Path(command[1])
    try:
        relative = _child_relative(script.relative_to(Path(root)).as_posix())
    except ValueError:
        return command
    if relative is None:
        return command
    return [executable, '--pilotage-cli', relative, *command[2:]]


def dispatch_child(arguments, root):
    """Run only an existing locally bundled script, preserving signed overlay routing."""
    if not arguments:
        raise ValueError('İç işlem komutu belirtilmedi.')
    relative = _child_relative(arguments[0])
    if relative is None:
        raise ValueError('Geçersiz iç işlem adı.')
    root = Path(root)
    script = root / relative
    if (not script.is_file() or
            any(path.is_symlink() or path.is_junction() for path in
                (script, *script.parents))):
        raise FileNotFoundError('İç işlem dosyası pakette bulunamadı: ' + relative)
    # A signed overlay also owns child commands; use the exact qualified
    # module for modular paths, never bypass the verified code snapshot.
    from signed_code_overlay import verified_child_source
    source = verified_child_source(relative.removesuffix('.py').replace('/', '.'))
    previous_argv = sys.argv
    sys.argv = [str(script), *arguments[1:]]
    try:
        if source is None:
            runpy.run_path(str(script), run_name='__main__')
        else:
            module = ModuleType('__main__')
            module.__file__ = str(script)
            module.__package__ = ''
            previous_main = sys.modules.get('__main__')
            sys.modules['__main__'] = module
            try:
                exec(compile(source, str(script), 'exec'), module.__dict__)
            finally:
                if previous_main is None:
                    sys.modules.pop('__main__', None)
                else:
                    sys.modules['__main__'] = previous_main
    except SystemExit as exc:
        return exc.code if type(exc.code) is int else (0 if exc.code is None else 1)
    finally:
        sys.argv = previous_argv
    return 0
