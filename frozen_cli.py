"""Strict local child-command dispatch for the installed PyInstaller executable."""
from pathlib import Path
import runpy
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
    if (not filename.endswith('.py') or filename != Path(filename).name
            or filename.startswith(('.', '_')) or filename in {'main.py', 'frozen_cli.py'}):
        raise ValueError('Geçersiz iç işlem adı.')
    script = Path(root) / filename
    if not script.is_file() or script.is_symlink():
        raise FileNotFoundError('İç işlem dosyası pakette bulunamadı: ' + filename)
    sys.argv = [str(script), *arguments[1:]]
    try:
        runpy.run_path(str(script), run_name='__main__')
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
    return 0
