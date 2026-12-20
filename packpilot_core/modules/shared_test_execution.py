"""Common, cancellation-aware, unbuffered transport for project-owned test recipes.

The test recipe is selected and fingerprinted by test_recipes/project_test_contract.
This module never discovers or silently authorizes scripts.
"""
import os
import sys
from pathlib import Path


def child_environment(parent=None, child=None):
    env = dict(os.environ if parent is None else parent)
    if child:
        env.update(child)
    env.pop('PILOTAGE_CONTROL_FILE', None)
    env.pop('PILOTAGE_CONTROL_TOKEN', None)
    # Buffering affects the visibility of progress, not the actual test budget.
    env['PYTHONUNBUFFERED'] = '1'
    return env


def pytest_file_environment(source, parent=None):
    """Preserve suite-local imports when pytest is isolated per test file.

    Full-suite invocation makes test helper modules importable in some projects
    through pytest collection. A fresh process per file must retain that
    context without changing global Python paths or discovering new commands.
    """
    from path_safety import resolve_existing
    root = resolve_existing(source)
    env = dict(os.environ if parent is None else parent)
    paths = [str(root)]
    from test_recipes import _python_component_dirs
    for name in ('tests', 'update_tests', *(component + '/' + sub
                  for component in _python_component_dirs(root) for sub in ('tests', 'update_tests'))):
        directory = root / name
        if directory.is_dir() and not directory.is_symlink() and not directory.is_junction() and directory.resolve().is_relative_to(root):
            paths.append(str(directory))
    previous = env.get('PYTHONPATH', '')
    if previous:
        paths.append(previous)
    env['PYTHONPATH'] = os.pathsep.join(paths)
    return env


def resolve_test_python(command, source, *, selected=None):
    """Prefer an existing project venv; never guess PATH or execute a project script.

    A managed source snapshot often excludes .venv.  In that case the explicit
    selected interpreter (when present) or the existing command is retained.
    """
    result = [str(part) for part in command]
    if not result:
        raise ValueError('Boş test komutu')
    executable = Path(result[0]).name.casefold()
    python = executable in ('python', 'python.exe', 'python3', 'python3.exe') or (
        Path(result[0]).resolve() == Path(sys.executable).resolve())
    if not python:
        return result
    # A prepared, explicitly selected interpreter must not be shadowed by a
    # source-owned .venv. Only host Python can be redirected to that venv.
    selected_binary = Path(result[0])
    if (selected_binary.is_absolute() and selected_binary.is_file()
            and not selected_binary.is_symlink()
            and selected_binary.resolve() != Path(sys.executable).resolve()):
        return result
    root = Path(source)
    candidates = [root / '.venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')]
    for candidate in candidates:
        if (candidate.is_file() and not candidate.is_symlink()
                and not any(parent.is_symlink() or parent.is_junction()
                            for parent in (candidate.parent, candidate.parent.parent))):
            result[0] = str(candidate)
            return result
    if selected:
        path = Path(selected)
        if not path.is_file() or path.is_symlink():
            raise ValueError('Seçilen Python yorumlayıcısı güvenli veya mevcut değil')
        result[0] = str(path)
    return result


def run_project_test(command, *, source, base_env=None, child_env=None,
                     timeout=None, cancelled=None, on_line=None, selected_python=None,
                     track_pytest=True):
    """Stream all technology families through the same owned process policy."""
    from process_tree import run_owned_command_streaming
    command = resolve_test_python(command, source, selected=selected_python)
    env = child_environment(base_env, child_env)
    from native_test_progress import NativeFileTestProgress, progress_line
    tracker = NativeFileTestProgress()
    from pytest_stream_progress import PytestStreamProgress
    pytest_tracker = PytestStreamProgress()
    # A callback that already prints to stdout must never cause a second echo.
    # Only one component owns the child's raw output.
    def callback(line):
        if on_line is not None:
            on_line(line)
        measured = tracker.accept(line)
        if measured is None and track_pytest:
            measured = pytest_tracker.accept(line)
        if measured is not None:
            report = progress_line(measured)
            if on_line is not None:
                on_line(report)
            else:
                print(report, flush=True)
    print('PROJECT_TEST_RUNTIME=' + __import__('json').dumps({
        'executable': command[0], 'working_directory': str(source),
        'timeout_seconds': timeout, 'unbuffered': True,
    }, ensure_ascii=False), flush=True)
    return run_owned_command_streaming(
        command, cwd=str(source), env=env, timeout=timeout,
        cancelled=cancelled, on_line=callback, check=False, echo=on_line is None)
