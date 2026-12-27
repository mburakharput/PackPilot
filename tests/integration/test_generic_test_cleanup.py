import subprocess
import sys
from types import SimpleNamespace

import pytest

import generic_exe
import process_tree
from operation_result_summary import friendly_failure


def test_locked_cleanup_does_not_hide_output_result(tmp_path, monkeypatch, capsys):
    def locked(path, **kwargs):
        raise PermissionError('WinError 32: source locked')

    monkeypatch.setattr(generic_exe.shutil, 'rmtree', locked)
    with generic_exe.workspace(tmp_path) as work:
        assert work.is_dir()
    assert 'WORKSPACE_CLEANUP=failed' in capsys.readouterr().out


def test_locked_cleanup_keeps_original_failure(tmp_path, monkeypatch):
    def locked(path, **kwargs):
        raise PermissionError('cleanup locked')

    monkeypatch.setattr(generic_exe.shutil, 'rmtree', locked)
    with pytest.raises(ValueError, match='original build error'):
        with generic_exe.workspace(tmp_path):
            raise ValueError('original build error')


def test_timeout_stops_process_tree_before_waiting_for_parent(monkeypatch):
    events = []

    class Process:
        returncode = None
        stdin = stdout = stderr = None

        def communicate(self, timeout):
            if self.returncode is None:
                events.append('timeout')
                raise subprocess.TimeoutExpired(['example'], timeout)
            return '', ''

        def poll(self):
            return self.returncode

        def wait(self, timeout=None):
            events.append('wait')
            return self.returncode

        def kill(self):
            raise AssertionError('Tree termination should have stopped the parent')

    process = Process()

    def stop(owned):
        assert owned is process
        events.append('tree-stop')
        process.returncode = -1
        return True

    monkeypatch.setattr(process_tree.subprocess, 'Popen', lambda *args, **kwargs: process)
    monkeypatch.setattr(process_tree, 'force_stop_owned_tree', stop)
    with pytest.raises(subprocess.TimeoutExpired):
        process_tree.run_owned_command(['example'], timeout=1)
    assert events == ['timeout', 'tree-stop', 'wait']


def test_owned_command_captures_real_child_output():
    result = process_tree.run_owned_command(
        [sys.executable, '-c', 'print("ready")'], timeout=10, capture_output=True, text=True, check=True,
    )
    assert result.stdout.strip() == 'ready'


def test_file_lock_message_takes_precedence_over_unrelated_manifest_log():
    result = friendly_failure([
        'test_missing_manifest passed',
        'PAKET_HATASI=[WinError 32] Dosya başka bir işlem tarafından kullanılıyor',
    ])
    assert 'başka bir süreç' in result[0]


def test_pilotage_suite_uses_its_isolated_windows_runner(tmp_path, monkeypatch):
    source = tmp_path / 'source'
    source.mkdir()
    work = tmp_path / 'work'
    work.mkdir()
    for relative in ('main.py', 'frozen_cli.py', 'generic_exe.py', 'tools/run_audit_tests.py', 'tests/test_sample.py'):
        path = source / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('pass', encoding='utf-8')
    calls = []
    monkeypatch.setattr(generic_exe, 'run', lambda command, cwd, **kwargs: calls.append((command, kwargs)))
    assert generic_exe.python_project_checks(
        [sys.executable], source, source / 'main.py', {}, work, SimpleNamespace(cancel_file=None),
    )
    assert calls[0][0][1] == str(source / 'tools/run_audit_tests.py')
    assert calls[0][1]['timeout'] is None


def test_timed_out_python_test_does_not_leave_a_child_running(tmp_path):
    import time

    marker = tmp_path / 'orphan-finished.txt'
    child = 'import time; from pathlib import Path; time.sleep(2); Path(' + repr(str(marker)) + ').write_text("orphan")'
    parent = ('import subprocess,sys,time; '
              'subprocess.Popen([sys.executable,"-c",' + repr(child) + ']); time.sleep(60)')
    with pytest.raises(subprocess.TimeoutExpired):
        process_tree.run_owned_command([sys.executable, '-c', parent], timeout=0.7)
    time.sleep(2.3)
    assert not marker.exists()


def test_cleanup_removes_owned_directory(tmp_path):
    with generic_exe.workspace(tmp_path) as work:
        (work / 'source').mkdir()
        (work / 'source' / 'example.py').write_text('pass', encoding='utf-8')
    assert not work.exists()
