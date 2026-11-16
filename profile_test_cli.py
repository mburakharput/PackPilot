"""Run only the existing, fingerprinted project test recipe before profile builds."""
import argparse
import hashlib
import os
import shutil
import subprocess
from pathlib import Path
from path_safety import resolve_existing

from test_recipes import describe


def _command_for_platform(command, *, windows=None, which=shutil.which):
    windows = os.name == 'nt' if windows is None else windows
    result = list(command)
    if not result:
        raise ValueError('Boş test komutu reddedildi')
    if windows:
        executable = Path(result[0]).name.casefold()
        if executable in ('npm', 'npm.cmd'):
            result[0] = which('npm.cmd') or 'npm.cmd'
        elif executable in ('npx', 'npx.cmd'):
            result[0] = which('npx.cmd') or 'npx.cmd'
    return result


def _isolated_test_environment():
    """Keep parent-job controls out of independently created test fixtures.

    The outer worker retains its control variables and still gates the real
    source/test/build job.  Only the *child test process* is isolated.
    """
    environment = os.environ.copy()
    environment.pop('PILOTAGE_CONTROL_FILE', None)
    environment.pop('PILOTAGE_CONTROL_TOKEN', None)
    return environment


def _verify_fingerprints(root, expected):
    for relative, digest in expected.items():
        raw_path = root / relative
        if any(p.is_symlink() or p.is_junction() for p in (raw_path, *raw_path.parents)):
            raise ValueError('Test girdisi bağlantı olamaz: ' + relative)
        path = resolve_existing(raw_path)
        if not path.is_relative_to(root) or path.is_symlink() or not path.is_file():
            raise ValueError('Test girdisi eksik veya kaynak dışında: ' + relative)
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != digest:
            raise ValueError('Test girdisi değişti; paketleme engellendi: ' + relative)


def execute(app, source, version, *, runner=None, emit=print, which=shutil.which,
            windows=None, source_analysis=True, on_command_passed=None):
    root = resolve_existing(source)
    if not version and app in {'izrota', 'e-okul-yardimcisi'}:
        import json
        version = json.loads((root / 'manifest.json').read_text(encoding='utf-8-sig'))['version']
    recipe = describe(root, app, version)
    if not recipe.get('commands'):
        raise ValueError('Boş test tarifi')
    _verify_fingerprints(root, recipe['fingerprints'])
    windows = os.name == 'nt' if windows is None else windows
    if windows:
        uses_node = any(Path(c[0]).name.casefold() in {'node', 'node.exe', 'npm', 'npm.cmd', 'npx', 'npx.cmd'} for c in recipe['commands'])
        if uses_node and not which('node.exe'):
            raise RuntimeError('Node.js bulunamadı; Öğretmen Asistanı testleri çalıştırılamaz')
        if any(Path(command[0]).name.casefold().startswith(('npm', 'npx'))
               for command in recipe['commands']) and not which('npm.cmd'):
            raise RuntimeError('npm.cmd bulunamadı; Node.js kurulumu doğrulanamadı')
        if any(Path(command[0]).name.casefold().startswith('npx') for command in recipe['commands']) and not which('npx.cmd'):
            raise RuntimeError('npx.cmd bulunamadı; Node.js test araçları çalıştırılamaz')

    run = runner or subprocess.run
    child_env = _isolated_test_environment()
    for index, original in enumerate(recipe['commands'], 1):
        command = _command_for_platform(original, windows=windows, which=which)
        if recipe['mode'] == 'pilotage-smoke' and command[1:3] == ['packpilot_package.py', '.']:
            command[1:3] = [str(root / 'packpilot_package.py'), str(root)]
        emit(f'Test komutu {index}/{len(recipe["commands"])}: {Path(command[0]).name}')
        result = run(command, cwd=str(root), check=False, capture_output=True,
                     text=True, encoding='utf-8', errors='replace', env=child_env)
        if result.stdout:
            emit(result.stdout.rstrip())
        if result.stderr:
            emit(result.stderr.rstrip())
        if result.returncode:
            raise RuntimeError(f'Test komutu {index} başarısız oldu (kod {result.returncode})')

        if on_command_passed is not None:
            on_command_passed(index, len(recipe['commands']))

    _verify_fingerprints(root, recipe['fingerprints'])
    if describe(root, app, version) != recipe:
        raise ValueError('Test tarifi çalıştırma sırasında değişti')
    emit(f'Test tarifi geçti: {recipe["mode"]} · {len(recipe["commands"])} komut')
    result = {'app': app, 'version': version, 'mode': recipe['mode'],
              'command_count': len(recipe['commands']),
              'fingerprints': recipe['fingerprints']}
    if source_analysis:
        result['source_analysis'] = analyze_python_source(root, emit)
        _verify_fingerprints(root, recipe['fingerprints'])
        if describe(root, app, version) != recipe:
            raise ValueError('Test tarifi kaynak analizi sırasında değişti')
    return result


def analyze_python_source(root, emit):
    import json
    from tempfile import TemporaryDirectory
    from types import SimpleNamespace

    from generic_exe import builder_python, choose_entry, python_project_checks, python_startup_checks
    from technology_detection import detect_project

    technology = detect_project(root)['primary']
    if technology != 'python' and not (technology == 'unknown' and
                                       any((root / name).is_file() for name in ('main.py', 'app.py', '__main__.py'))):
        return {'status': 'unsupported', 'technology': technology}
    try:
        entry = choose_entry(root, None)
    except ValueError as exc:
        result = {'status': 'not_verified', 'reason': str(exc)}
    else:
        result = {'status': 'checked', 'entry': entry.relative_to(root).as_posix()}
        args = SimpleNamespace(cancel_file=None)
        env = {**_isolated_test_environment(), 'PYTHONPATH': str(root), 'PYTHONDONTWRITEBYTECODE': '1'}
        try:
            with TemporaryDirectory(prefix='pilotage-profile-checks-') as work:
                python = builder_python()
                result['startup'] = python_startup_checks(python, root, entry, Path(work), env)
                result['behavior_tests_passed'] = python_project_checks(
                    python, root, entry, env, Path(work), args, include_pytest=False,
                    emit=lambda message: emit('PROFILE_' + message if message.startswith('PROJECT_') else message),
                )
                result['test_plan'] = args.project_test_plan
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            result.update(status='failed', reason=str(exc))
    emit('PROFILE_SOURCE_ANALYSIS=' + json.dumps(result, ensure_ascii=False))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description='Uygulama profilinin kayıtlı test tarifini çalıştırır')
    parser.add_argument('--app', required=True)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--expected-version', required=True)
    args = parser.parse_args(argv)
    try:
        execute(args.app, args.source, args.expected_version)
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(1, 'Testler başarısız; paketleme durduruldu: ' + str(exc) + '\n')


if __name__ == '__main__':
    raise SystemExit(main())
