"""Real subprocess regression coverage for test fail-fast/progress/pause."""
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

from pytest_stream_progress import PytestStreamProgress
from shared_test_execution import run_project_test
from operation_control import Control


def test_pytest_stream_progress_only_counts_real_finished_items():
    tracker = PytestStreamProgress()
    assert tracker.accept('collected 4 items') == {
        'phase': 'project-tests', 'completed': 0, 'total': 4, 'unit': 'tests',
        'passed': 0, 'failed': 0, 'skipped': 0, 'last_test': ''}
    assert tracker.accept('tests/test_hello.py::test_first PASSED [ 25%]')['completed'] == 1
    failed = tracker.accept('tests/test_hello.py::test_second FAILED [ 50%]')
    assert failed['failed'] == 1 and failed['completed'] == 2
    assert tracker.accept('tests/test_hello.py::test_second FAILED [ 50%]')['completed'] == 2
    assert tracker.accept('PACKAGING_PROGRESS={"phase":"project-tests"}') is None
    assert tracker.accept('tests/test_hello.py::test_last PASSED [100%]') is None


def test_streamed_pytest_failure_is_visible_to_event_consumer(tmp_path):
    (tmp_path / 'test_sample.py').write_text(
        'def test_ok(): assert True\n'
        'def test_fail(): assert False\n'
        'def test_not_run(): raise RuntimeError("must not run")\n', encoding='utf-8')
    seen = []
    result = run_project_test([sys.executable, '-m', 'pytest', '-v', '--maxfail=1',
                               '-p', 'no:cacheprovider', 'test_sample.py'],
                              source=tmp_path, timeout=20, on_line=seen.append)
    assert result.returncode != 0
    assert any('test_fail FAILED' in row for row in seen)
    assert not any('test_not_run PASSED' in row or 'test_not_run FAILED' in row for row in seen)
    progresses = [json.loads(row.split('=', 1)[1]) for row in seen
                  if row.startswith('PACKAGING_PROGRESS=')]
    assert progresses and progresses[-1]['failed'] == 1
    assert progresses[-1]['completed'] < progresses[-1]['total']


def test_packpilot_audit_runner_enforces_fail_first():
    script = (Path(__file__).resolve().parents[1] / 'tools/run_audit_tests.py').read_text(encoding='utf-8')
    assert "arguments.append('--maxfail=1')" in script
    assert "control.checkpoint('Pytest testi öncesi:" in script


def test_explicit_pytest_recipes_receive_fail_first():
    script = (Path(__file__).resolve().parents[1] / 'src/packaging/profile_test_cli.py').read_text(encoding='utf-8')
    assert "command.append('--maxfail=1')" in script


def test_real_pytest_child_pauses_and_resumes_without_restarting(tmp_path):
    root = Path(__file__).resolve().parents[1]
    testcase = tmp_path / 'test_child_pause.py'
    testcase.write_text('def test_one(): assert True\ndef test_two(): assert True\n', encoding='utf-8')
    control = Control.create(tmp_path / 'controls', 'test-app')
    control.request('pause')
    env = {**os.environ, 'PYTHONPATH': str(root),
           'PILOTAGE_TEST_CONTROL_FILE': str(control.path),
           'PILOTAGE_TEST_CONTROL_TOKEN': control.token}
    process = subprocess.Popen(
        [sys.executable, str(root / 'tools/run_audit_tests.py'), '-v',
         '-o', 'addopts=', str(testcase)], cwd=str(root), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        deadline = time.monotonic() + 12
        while control.status()['phase'] != 'paused' and time.monotonic() < deadline:
            if process.poll() is not None:
                raise AssertionError('Test ended before pausing: ' + process.communicate()[0])
            time.sleep(.05)
        assert control.status()['phase'] == 'paused'
        assert process.poll() is None
        control.request('running')
        output, _ = process.communicate(timeout=15)
        assert process.returncode == 0, output[-1000:]
        assert '2 passed' in output
    finally:
        if process.poll() is None:
            process.kill()
            process.wait(timeout=5)
