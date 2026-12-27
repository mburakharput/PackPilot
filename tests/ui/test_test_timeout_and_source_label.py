import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from project_test_timeout import test_timeout_seconds as deadline_seconds


def test_default_and_configured_deadline():
    assert deadline_seconds({}) is None
    assert deadline_seconds({'PILOTAGE_PROJECT_TEST_TIMEOUT': '1200'}) == 1200
    for value in ('0', '-1', 'abc', '999999999999'):
        with pytest.raises(ValueError):
            deadline_seconds({'PILOTAGE_PROJECT_TEST_TIMEOUT': value})


def test_pytest_output_is_streamed_and_deadline_is_configurable(monkeypatch, tmp_path, capsys):
    import generic_exe
    import profile_test_cli
    import process_tree
    seen = {}

    def fake_execute(*a, runner, **k):
        runner(['python', '-m', 'pytest', '-q', 'tests'], cwd=str(tmp_path), check=False,
               capture_output=True, text=True, encoding='utf-8', errors='replace',
               env={})
        return {'mode': 'pytest', 'command_count': 1, 'fingerprints': {}}

    def fake_stream(command, *, timeout, on_line, **kwargs):
        seen.update(command=command, timeout=timeout, kwargs=kwargs)
        print('test_fake_example.py::test_one PASSED', flush=True)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(profile_test_cli, 'execute', fake_execute)
    monkeypatch.setattr(process_tree, 'run_owned_command_streaming', fake_stream)
    monkeypatch.setattr(__import__('generic_job_evidence'), 'profile_passed', lambda result: None)
    assert generic_exe.planned_project_checks(tmp_path, {'PILOTAGE_PROJECT_TEST_TIMEOUT':'1800'}) is True
    assert seen['timeout'] == 1800
    assert 'capture_output' not in seen['kwargs']
    assert 'test_fake_example.py::test_one PASSED' in capsys.readouterr().out


def test_timeout_reported_separately_from_test_failure(monkeypatch, tmp_path, capsys):
    import generic_exe
    import profile_test_cli
    import process_tree
    def fake_execute(*a, runner, **k):
        runner(['python', '-m', 'pytest', 'tests'], cwd=str(tmp_path), check=False,
               capture_output=True, text=True, encoding='utf-8', errors='replace', env={})
        return {}
    def fake_stream(command, *, timeout, **kwargs):
        raise subprocess.TimeoutExpired(command, timeout)
    monkeypatch.setattr(profile_test_cli, 'execute', fake_execute)
    monkeypatch.setattr(process_tree, 'run_owned_command_streaming', fake_stream)
    assert generic_exe.planned_project_checks(tmp_path, {}) is False
    output = capsys.readouterr().out
    assert 'PROJECT_TESTS_TIMEOUT=' in output
    assert 'testlerin başarısız olduğu kanıtlanmadı' in output
    assert 'testlerin başarısız olduğu kanıtlanmadı' in output


def test_windows_setup_remains_build_recipe_not_main_language(tmp_path):
    from project_technology_label import local_label
    (tmp_path / 'requirements.txt').write_text('PySide6>=6.8\n', encoding='utf-8')
    (tmp_path / 'main.py').write_text('from PySide6.QtWidgets import QApplication\n', encoding='utf-8')
    assert local_label(tmp_path, 'python') == 'Python + PySide6'


def test_no_default_cutoff_still_allows_completed_process_and_cancellation():
    import sys
    from process_tree import run_owned_command, run_owned_command_streaming
    result = run_owned_command([sys.executable, '-c', 'print("done")'],
                               timeout=None, capture_output=True, text=True)
    assert result.returncode == 0 and 'done' in result.stdout
    seen = []
    result = run_owned_command_streaming(
        [sys.executable, '-u', '-c', 'print("streamed")'],
        timeout=None, on_line=seen.append)
    assert result.returncode == 0 and seen == ['streamed']
    import pytest
    with pytest.raises(InterruptedError):
        run_owned_command_streaming(
            [sys.executable, '-u', '-c', 'import time; time.sleep(10)'],
            timeout=None, on_line=seen.append, cancelled=lambda: True)


def test_explicit_deadline_remains_opt_in():
    assert deadline_seconds({'PILOTAGE_PROJECT_TEST_TIMEOUT': '1800'}) == 1800
    assert deadline_seconds({'PILOTAGE_PROJECT_TEST_TIMEOUT': '86400'}) == 86400
