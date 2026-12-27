"""r417: all project types share actual streaming and owned cancellation."""
import json
import sys
import subprocess
from pathlib import Path

import pytest

from shared_test_execution import child_environment, resolve_test_python, run_project_test


def test_child_environment_removes_parent_job_control():
    env = child_environment({'PILOTAGE_CONTROL_FILE': 'secret', 'PYTHONUTF8': '1'},
                            {'PILOTAGE_CONTROL_TOKEN': 'secret', 'VISIBLE': 'yes'})
    assert 'PILOTAGE_CONTROL_FILE' not in env
    assert 'PILOTAGE_CONTROL_TOKEN' not in env
    assert env['PYTHONUNBUFFERED'] == '1'
    assert env['VISIBLE'] == 'yes'


def test_non_pytest_tool_also_streams_before_exit(tmp_path, capsys):
    seen = []
    result = run_project_test([sys.executable, '-c',
        'import time; print("GEÇTİ: test_one.py | test=1 | sure=0.1sn | kod=0", flush=True); time.sleep(.1)'],
        source=tmp_path, on_line=seen.append)
    assert result.returncode == 0
    assert any('GEÇTİ: test_one.py' in line for line in seen)
    assert 'PROJECT_TEST_RUNTIME=' in capsys.readouterr().out


def test_failed_non_pytest_tool_retains_nonzero(tmp_path):
    result = run_project_test([sys.executable, '-c', 'raise SystemExit(7)'], source=tmp_path)
    assert result.returncode == 7


def test_python_fallback_when_snapshot_has_no_venv(tmp_path):
    command = resolve_test_python([sys.executable, '-m', 'pytest', '-v', 'tests'], tmp_path)
    assert Path(command[0]).resolve() == Path(sys.executable).resolve()


def test_cancel_preserved_without_900_second_default(tmp_path):
    with pytest.raises(InterruptedError):
        run_project_test([sys.executable, '-c', 'import time; time.sleep(20)'],
                         source=tmp_path, cancelled=lambda: True)
