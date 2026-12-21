"""Strict local child-command dispatch for the installed PyInstaller executable."""
from pathlib import Path
import re
import runpy
from types import ModuleType
import sys


def adapt_child_command(command, *, frozen, executable, root):
    """Keep source-mode commands unchanged; dispatch bundled CLI modules in frozen mode."""
    command = list(command)
    if not frozen or len(command) < 2 or Path(command[0]) != Path(executable):
        return command
    script = Path(command[1])
    if script.suffix != '.py' or script.parent != Path(root):
        return command
    return [executable, '--pilotage-cli', script.name, *command[2:]]


def dispatch_child(arguments, root):
    """Run only an existing, locally bundled top-level Python script."""
    if not arguments:
        raise ValueError('İç işlem komutu belirtilmedi.')
    filename = arguments[0]
    if (not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*\.py', filename) or filename != Path(filename).name
            or filename.startswith(('.', '_')) or filename in {'main.py', 'frozen_cli.py'}):
        raise ValueError('Geçersiz iç işlem adı.')
    script = Path(root) / filename
    if not script.is_file() or script.is_symlink() or script.is_junction():
        raise FileNotFoundError('İç işlem dosyası pakette bulunamadı: ' + filename)
    # A signed overlay also owns child commands; runpy.run_path on the
    # installed raw .py would bypass the verified code snapshot.
    from signed_code_overlay import verified_child_source
    source = verified_child_source(script.stem)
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
