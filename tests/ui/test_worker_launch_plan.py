"""Qt-independent tests for the first main.py extraction."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
import os
import subprocess
import sys
from pathlib import Path

from types import SimpleNamespace

from worker_launch_plan import prepare_worker_launch

ROOT = Path(__file__).resolve().parents[2]


def test_unfrozen_launch_preserves_command_and_utf8_environment(monkeypatch):
    monkeypatch.setenv('PACKPILOT_TEST_MARKER', 'inherited')
    command = [sys.executable, str(ROOT / 'src/packaging/tool_check.py'), '--help']
    actual, env, options = prepare_worker_launch(command, {'PACKPILOT_TEST_EXTRA': 'yes',
                                                          'PYTHONIOENCODING': 'cp1254'},
                                                   root=ROOT, frozen=False, executable=sys.executable)
    assert actual == command
    assert env['PACKPILOT_TEST_MARKER'] == 'inherited'
    assert env['PACKPILOT_TEST_EXTRA'] == 'yes'
    assert env['PYTHONIOENCODING'] == 'utf-8'
    assert env['PYTHONUTF8'] == env['PYTHONUNBUFFERED'] == '1'
    assert isinstance(options, dict)
    assert 'start_new_session' in options if os.name != 'nt' else 'creationflags' in options


def test_launch_planner_does_not_mutate_inputs():
    command = [sys.executable, str(ROOT / 'src/packaging/tool_check.py')]
    extra = {'MARKER': 'one'}
    previous_command = command[:]
    previous_extra = extra.copy()
    prepare_worker_launch(command, extra, root=ROOT, frozen=False, executable=sys.executable)
    assert command == previous_command
    assert extra == previous_extra


def test_windows_creation_flags_hide_console(monkeypatch):
    import worker_launch_plan as plan
    monkeypatch.setattr(plan, 'os', SimpleNamespace(name='nt', environ=os.environ))
    monkeypatch.setattr(plan.subprocess, 'CREATE_NO_WINDOW', 0x08000000, raising=False)
    monkeypatch.setattr(plan, 'popen_group_options', lambda: {'creationflags': 512})
    command = [sys.executable, str(ROOT / 'src/packaging/tool_check.py')]
    _command, _env, options = plan.prepare_worker_launch(command, {}, root=ROOT,
                                                        frozen=False, executable=sys.executable)
    assert options['creationflags'] & subprocess.CREATE_NO_WINDOW if hasattr(subprocess, 'CREATE_NO_WINDOW') else options['creationflags'] & 0x08000000
    assert options['creationflags'] & 512


def test_main_window_worker_calls_pure_planner():
    import ast
    tree = ast.parse(read_window_sources(contract_anchor(__file__)))
    worker = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'PackageWorker')
    run = next(n for n in worker.body if isinstance(n, ast.FunctionDef) and n.name == 'run')
    assert any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
               and n.func.id == 'prepare_worker_launch' for n in ast.walk(run))
