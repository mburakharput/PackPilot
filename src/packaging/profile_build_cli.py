"""Run one reviewed profile build after its source checkout is prepared."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
from path_safety import resolve_existing
import argparse
import os
import shutil
import subprocess
from pathlib import Path


def _find_inno_setup(which=shutil.which, environ=None):
    environ = os.environ if environ is None else environ
    candidates = [which('ISCC.exe')]
    for base in (environ.get('LOCALAPPDATA'), environ.get('ProgramFiles(x86)'), environ.get('ProgramFiles')):
        if base:
            candidates.append(str(Path(base) / 'Programs' / 'Inno Setup 6' / 'ISCC.exe')
                              if base == environ.get('LOCALAPPDATA') else
                              str(Path(base) / 'Inno Setup 6' / 'ISCC.exe'))
    return next((Path(candidate) for candidate in candidates
                 if candidate and Path(candidate).is_file()), None)


def _powershell_command(command, iscc):
    if '-File' not in command:
        return command
    index = command.index('-File') + 1
    script = resolve_existing(Path(command[index]))
    if script.suffix.casefold() != '.ps1':
        return command
    program_files = iscc.resolve().parent.parent
    quote = lambda value: "'" + str(value).replace("'", "''") + "'"
    script_body = f"$env:ProgramFiles = {quote(program_files)}; & {quote(script)}"
    return [command[0], '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', script_body]


def execute(app, source, expected_version, *, runner=None, which=shutil.which, environ=None):
    from application_profiles import build_command
    env = dict(os.environ if environ is None else environ)
    if app == 'ogretmen-asistani':
        from teacher_public_env import inject_teacher_public_env
        env = inject_teacher_public_env(env)
    command = build_command(app, source, expected_version, which=which, environ=env)
    if not which('node.exe'):
        raise RuntimeError('Node.js bulunamadı; Öğretmen Asistanı Windows paketi oluşturulamaz')
    if not which('npm.cmd'):
        raise RuntimeError('npm.cmd bulunamadı; Node.js bağımlılıkları hazırlanamaz')
    iscc = _find_inno_setup(which=which, environ=env)
    if iscc is None:
        raise RuntimeError('Inno Setup 6 ISCC.exe bulunamadı; kurulum dosyası oluşturulamaz')
    standard_roots = {Path(value).resolve() for value in
                      (env.get('ProgramFiles(x86)'), env.get('ProgramFiles')) if value}
    if iscc.resolve().parent.parent not in standard_roots:
        command = _powershell_command(command, iscc)
    env['NEXT_PUBLIC_APP_VERSION'] = expected_version
    env['NEXT_TELEMETRY_DISABLED'] = '1'
    result = (runner or subprocess.run)(command, cwd=str(Path(source).resolve()),
                                        check=False, env=env)
    return result.returncode


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--app', choices=('ogretmen-asistani',), required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--expected-version', required=True)
    args = parser.parse_args(argv)
    try:
        return execute(args.app, args.source, args.expected_version)
    except (ValueError, OSError, RuntimeError) as exc:
        parser.exit(1, 'Derleme durduruldu: ' + str(exc) + '\n')


if __name__ == '__main__':
    raise SystemExit(main())
