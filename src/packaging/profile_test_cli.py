"""Run only the existing, fingerprinted project test recipe before profile builds."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import hashlib
import os
import shutil
import subprocess
import time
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
    file = environment.pop('PILOTAGE_CONTROL_FILE', None)
    token = environment.pop('PILOTAGE_CONTROL_TOKEN', None)
    if file and token:
        # Test runner uses these ONLY at safe pytest item boundaries.
        environment['PILOTAGE_TEST_CONTROL_FILE'] = file
        environment['PILOTAGE_TEST_CONTROL_TOKEN'] = token
    return environment



def _run_streamed(command, *, cwd, env, emit, track_pytest=True):
    """One streaming/cancellation transport for every project recipe."""
    from shared_test_execution import run_project_test
    return run_project_test(command, source=cwd, child_env=env,
                            timeout=None, on_line=emit, track_pytest=track_pytest)


def _safe_command_title(command):
    """Show the operation without dumping user-provided args or credentials."""
    executable = Path(command[0]).name
    args = [str(item) for item in command[1:]]
    if Path(executable).stem.casefold() == 'cargo' and 'test' in args:
        profile = 'release' if '--release' in args else 'debug'
        return 'cargo test · ' + profile + (' · --locked' if '--locked' in args else '')
    if Path(executable).stem.casefold() in ('npm', 'npx'):
        if '--prefix' in args and len(args) > args.index('--prefix') + 2:
            args = args[args.index('--prefix') + 2:]
        if args in (['ci'], ['test'], ['run', 'test'], ['run', 'typecheck'], ['run', 'type-check'], ['run', 'build'], ['run', 'check-types'], ['run', 'lint:types']):
            return executable + ' · ' + ' '.join(args)
    if '-m' in args and args.index('-m') + 1 < len(args):
        module = args[args.index('-m') + 1]
        if module == 'pytest':
            return executable + ' · pytest (test adları ve sonuçlar canlı)'
    if any(Path(item).name == 'packpilot_package.py' for item in args):
        return executable + ' · PackPilot test/derleme doğrulaması'
    safe = [item for item in args if item.startswith('-') and len(item) < 48
            and not any(secret in item.casefold() for secret in ('token', 'key', 'password', 'secret'))]
    return executable + ((' · ' + ' '.join(safe[:5])) if safe else '')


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
    """Measure only the project test recipe (not source copy/packaging)."""
    import json
    started = time.monotonic()
    status = 'failed'
    try:
        result = _execute_impl(app, source, version, runner=runner, emit=emit,
                               which=which, windows=windows,
                               source_analysis=source_analysis,
                               on_command_passed=on_command_passed)
        status = 'passed'
        return result
    except KeyboardInterrupt:
        status = 'cancelled'
        raise
    finally:
        seconds = max(0., time.monotonic() - started)
        duration = f'{int(seconds // 60)} dk {int(seconds % 60):02d} sn'
        emit('PROJECT_TEST_DURATION=' + json.dumps({
            'seconds': round(seconds, 3), 'formatted': duration, 'status': status
        }, ensure_ascii=False))


def _execute_impl(app, source, version, *, runner=None, emit=print, which=shutil.which,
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

    # Verify the selected native toolchain before starting test work.  This
    # preflight must not silently switch to another language or test engine.
    # Skip injected runners in deterministic fixtures, which mock the tool.
    if runner is None or getattr(runner, '_packpilot_real_runner', False):
        from project_native_preflight import inspect_toolchain
        inspect_toolchain(recipe, root, emit=emit)
    run = runner or subprocess.run
    emit('Test ortamı · çalışma klasörü: ' + str(root))
    emit('Test tarifi: ' + recipe['mode'] + ' · ' + str(len(recipe['commands'])) + ' komut')
    from shared_test_execution import child_environment
    child_env = child_environment(_isolated_test_environment())
    if recipe['mode'] in {'pytest-file-isolated', 'python-node-full-validation', 'python-multi-project-validation', 'verified-windows-test-chain'}:
        # Running a single pytest file changes Python's import setup compared
        # with running the complete suite. Preserve the project's existing
        # root and suite-directory imports (e.g. tests/_ass_preview_cases.py).
        # This affects child processes only; it never mutates sys.path or the
        # parent process environment.
        from shared_test_execution import pytest_file_environment
        child_env = pytest_file_environment(root, child_env)
    execution_commands = recipe['commands']
    # A project-specific Python runner supersedes generic pytest selection.
    # Prepare its dependency environment outside the immutable source snapshot.
    from project_test_environment import plan as test_environment_plan, prepare as prepare_test_environment
    from test_recipes import _python_component_dirs
    multi_python = recipe['mode'] in {'python-node-full-validation', 'python-multi-project-validation', 'verified-windows-test-chain'}
    managed_runner = runner is None or getattr(runner, '_packpilot_real_runner', False)
    def env_run(argv, *, cwd, env, on_line):
        if runner is None:
            return _run_streamed(argv, cwd=cwd, env=env, emit=on_line)
        return run(argv, cwd=cwd, check=False, capture_output=False,
                   text=True, encoding='utf-8', errors='replace', env=env,
                   on_line=on_line)

    execution_commands = []
    python_interpreter = os.path.normcase(__import__('sys').executable).casefold()
    prepared_envs = {}
    non_exact_dependencies = []
    for original in recipe['commands']:
        command = list(original)
        is_python = command and str(command[0]).casefold() == python_interpreter
        if is_python and managed_runner and (os.name == 'nt' or os.environ.get('PACKPILOT_TEST_ENV_AUTO') == '1'):
            # An independent Python component's own dependency files must not
            # be merged into an incompatible root venv. Choose by test target.
            component = root
            if multi_python:
                for part in _python_component_dirs(root):
                    if any(str(arg).replace('\\', '/').startswith(part + '/tests') or
                           str(arg).replace('\\', '/').startswith(part + '/update_tests')
                           for arg in command[1:]):
                        component = root / part
                        break
            scope = str(component)
            if scope not in prepared_envs:
                command_mode = ('pytest' if command[1:3] == ['-m', 'pytest']
                                else 'project-unittest-regression')
                spec = test_environment_plan(component, command_mode, include_nested=False)
                test_policy = __import__('os').environ.get('PACKPILOT_TEST_DEPENDENCY_POLICY', 'compatible')
                if test_policy == 'compatible' and spec:
                    # An unavailable project-local build has no compatible public
                    # equivalent. Allow test-only experimental recovery, never publish.
                    from project_test_environment import _PINNED
                    from test_wheel_recovery import wheel_candidates
                    for declared in spec.get('dependencies', ()):
                        pinned = _PINNED.fullmatch(declared.strip())
                        if (pinned and '+' in pinned.group(2)
                                and not wheel_candidates(spec.get('source', component), pinned.group(1), pinned.group(2))):
                            test_policy = 'experimental'
                            emit('TEST_DEPENDENCY_VALIDATION=' + __import__('json').dumps({
                                'status': 'automatic-test-only-recovery', 'package': pinned.group(1),
                                'version': pinned.group(2), 'release_eligible': False}))
                            break
                prepared_envs[scope] = prepare_test_environment(spec, run=env_run, emit=emit,
                                                                policy=test_policy)
                if prepared_envs[scope]:
                    env_marker = __import__('pathlib').Path(prepared_envs[scope]).parent.parent / 'packpilot-ready.json'
                    if env_marker.is_file():
                        details = __import__('json').loads(env_marker.read_text(encoding='utf-8'))
                        if details.get('substitutions'):
                            non_exact_dependencies.append({'component': scope,
                                                           'substitutions': details['substitutions']})
                            emit('TEST_DEPENDENCY_VALIDATION=' + __import__('json').dumps({
                                'status': 'experimental-test-only', 'component': scope,
                                'substitutions': details['substitutions']}, ensure_ascii=False))
            if prepared_envs[scope]:
                command[0] = prepared_envs[scope]
        execution_commands.append(command)
    expected_items = None
    expected_by_file = {}
    if recipe['mode'] == 'pytest-file-isolated':
        from pytest_collection import discover_isolated_commands
        # IMPORTANT: Generic Windows job execution injects a runner to preserve
        # cancellation, interpreter selection and process ownership.  The old
        # `runner is None` guard silently bypassed collection in real PackPilot.
        # Both pathways MUST discover the same test scope before execution.
        def discovery_run(command, *, cwd, env, on_line):
            if runner is None:
                return _run_streamed(command, cwd=cwd, env=env, emit=on_line)
            result = run(command, cwd=cwd, check=False, capture_output=False,
                         text=True, encoding='utf-8', errors='replace', env=env,
                         on_line=on_line)
            # A deterministic fake runner can return captured output instead of
            # invoking callbacks; real managed execution streams via on_line.
            for value in (getattr(result, 'stdout', None), getattr(result, 'stderr', None)):
                if value:
                    for line in value.splitlines():
                        on_line(line)
            return result
        _verify_fingerprints(root, recipe['fingerprints'])
        discovery_recipe = {**recipe, 'commands': execution_commands}
        execution_commands, expected_items, expected_by_file = discover_isolated_commands(
            root, discovery_recipe, child_env, emit, discovery_run)
        _verify_fingerprints(root, recipe['fingerprints'])
    completed_test_items = 0
    for index, original in enumerate(execution_commands, 1):
        command = _command_for_platform(original, windows=windows, which=which)
        if (len(command) >= 3 and command[1:3] == ['-m', 'pytest']
                and not any(arg in ('-x', '--exitfirst') or str(arg).startswith('--maxfail=')
                            for arg in command[3:])):
            command.append('--maxfail=1')
        emit(f'Test komutu {index}/{len(execution_commands)}: {_safe_command_title(command)}')
        emit('Test yürütücüsü: ' + str(command[0]))
        emit('PROJECT_TEST_CONTEXT=' + __import__('json').dumps({
            'mode': recipe['mode'], 'command_index': index,
            'command_count': len(execution_commands), 'working_directory': str(root),
            'executable': str(command[0]), 'unbuffered': True
        }, ensure_ascii=False))
        emit(f'Etkin test aşaması: {recipe["mode"]} · komut {index}/{len(execution_commands)}')
        if recipe['mode'] == 'pytest-file-isolated':
            from native_test_progress import progress_line
            emit('Aktif test dosyası: ' + command[-1])
            emit(progress_line({'phase': 'project-tests', 'completed': index - 1,
                                'total': len(execution_commands), 'unit': 'files',
                                'current_file': command[-1], 'work_offset': .15,
                                'work_share': .70}))
        command_started = time.monotonic()
        test_lines = []
        def test_output(line):
            # An isolated-file recipe has one global collection count. Ignore
            # per-process progress produced by injected transports so that
            # their local 0/1 and 1/1 counters cannot overwrite 1/N...N/N.
            if expected_items is not None and line.startswith('PACKAGING_PROGRESS='):
                return
            emit(line)
            if expected_items is not None and '::' in line and any(
                    mark in line for mark in
                    (' PASSED', ' FAILED', ' SKIPPED', ' XFAIL', ' XPASS', ' ERROR')):
                test_lines.append(line)
                # Every definitive pytest outcome counts as one completed item;
                # the per-file [10%] pytest percentage is NOT overall progress.
                file_completed = len(test_lines)
                expected_in_file = expected_by_file.get(str(command[-1]).replace('\\', '/'), 0)
                if file_completed <= expected_in_file:
                    from native_test_progress import progress_line
                    emit(progress_line({
                        'phase': 'project-tests',
                        'completed': completed_test_items + file_completed,
                        'total': expected_items, 'unit': 'tests',
                        'files_completed': index - 1, 'files_total': len(execution_commands),
                        'current_file': str(command[-1]),
                        'last_test': line.split('::', 1)[-1].split(' ', 1)[0],
                        'work_offset': .15, 'work_share': .70,
                    }))
        if runner is None:
            result = _run_streamed(command, cwd=str(root), env=child_env,
                                   emit=test_output, track_pytest=expected_items is None)
        elif expected_items is not None:
            # The injected runner must remain cancellation-aware and stream
            # each test line through exactly one callback, not a second echo.
            result = run(command, cwd=str(root), check=False, capture_output=False,
                         text=True, encoding='utf-8', errors='replace', env=child_env,
                         on_line=test_output)
            for value in (getattr(result, 'stdout', None), getattr(result, 'stderr', None)):
                if value:
                    for line in value.splitlines():
                        test_output(line)
        else:
            # Preserve legacy injected test-runner fixture contract for
            # nonisolated recipes, including captured stdout/stderr.
            result = run(command, cwd=str(root), check=False, capture_output=True,
                         text=True, encoding='utf-8', errors='replace', env=child_env)
            if getattr(result, 'stdout', None):
                emit(result.stdout.rstrip())
            if getattr(result, 'stderr', None):
                emit(result.stderr.rstrip())
        emit('PROJECT_TEST_COMMAND_DURATION=' + __import__('json').dumps({
            'index': index, 'total': len(execution_commands),
            'seconds': round(time.monotonic() - command_started, 3),
            'exit_code': result.returncode, 'name': _safe_command_title(command)
        }, ensure_ascii=False))
        if result.returncode:
            raise RuntimeError(f'Test komutu {index} başarısız oldu (kod {result.returncode})')
        if expected_items is not None:
            file = str(command[-1]).replace('\\', '/')
            observed = len(test_lines)
            expected = expected_by_file[file]
            if observed != expected:
                raise RuntimeError(f'Test kapsamı değişti: {file} ({observed}/{expected}); '
                                   'eksik testler başarı sayılamaz')

        if expected_items is not None:
            completed_test_items += len(test_lines)
        elif recipe['mode'] == 'pytest-file-isolated':
            from native_test_progress import progress_line
            emit(progress_line({'phase': 'project-tests', 'completed': index,
                                'total': len(execution_commands), 'unit': 'files',
                                'current_file': command[-1], 'work_offset': .15,
                                'work_share': .70}))
        if recipe['mode'] in {'python-node-full-validation', 'node-full-validation', 'cargo-node-tests',
                             'python-multi-project-validation', 'verified-windows-test-chain'}:
            from native_test_progress import progress_line
            emit(progress_line({'phase': 'project-tests', 'completed': index,
                                'total': len(execution_commands), 'unit': 'commands',
                                'current_file': _safe_command_title(command),
                                'work_offset': .15, 'work_share': .70}))
        if on_command_passed is not None:
            on_command_passed(index, len(execution_commands))

    _verify_fingerprints(root, recipe['fingerprints'])
    if describe(root, app, version) != recipe:
        raise ValueError('Test tarifi çalıştırma sırasında değişti')
    emit(f'Test tarifi geçti: {recipe["mode"]} · {len(execution_commands)} komut')
    result = {'app': app, 'version': version, 'mode': recipe['mode'],
              'command_count': len(execution_commands),
              'fingerprints': recipe['fingerprints']}
    if non_exact_dependencies:
        result['non_exact_dependencies'] = non_exact_dependencies
        result['release_eligible'] = False
    if expected_items is not None:
        result['collected_test_count'] = expected_items
        result['declared_file_count'] = len(recipe['commands'])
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
        # The workflow reads this CLI through a pipe; every test event must
        # reach the UI without waiting for Python's block-buffered stdout.
        execute(args.app, args.source, args.expected_version,
                emit=lambda message: print(message, flush=True))
        return 0
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        parser.exit(1, 'Testler başarısız; paketleme durduruldu: ' + str(exc) + '\n')


if __name__ == '__main__':
    raise SystemExit(main())
