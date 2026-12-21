"""Managed stage/recovery policy and real cross-process lease regressions."""
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from common_job_workspace import create, record, state, invalidate
from job_lock import locked, operation_status, recover_local
from packpilot_core.managed_workflow import recovery_plan
from recovery_storage import write


@pytest.fixture
def job(tmp_path):
    return create(tmp_path / 'Jobs', 'packpilot', '1.3.24')


def test_common_recovery_uses_verified_prefix_not_later_success():
    result = recovery_plan({'app': 'packpilot', 'recorded_steps': ['source', 'build'],
                            'verified_steps': ['source', 'build']})
    assert result['verified_prefix'] == ['source']
    assert result['next_action'] == 'test'
    assert result['execution_authorized'] is result['publication_authorized'] is False


@pytest.mark.parametrize('step', ['draft', 'publish', 'remote_verify'])
def test_remote_needs_reconciliation_even_if_local_is_invalid(step):
    report = {'app': 'packpilot', 'recorded_steps': [step], 'verified_steps': []}
    assert recovery_plan(report)['next_action'] == 'remote-review'
    assert recovery_plan(report, locked=True)['next_action'] == 'operation-review'


def test_generic_candidate_never_advances_to_sign():
    report = {'app': 'generic-project', 'recorded_steps': ['source', 'test', 'build'],
              'verified_steps': ['source', 'test', 'build']}
    assert recovery_plan(report)['next_action'] == 'candidate-review'


def test_generic_incomplete_candidate_never_suggests_sign():
    report = {'app': 'generic-project', 'recorded_steps': ['source', 'build'],
              'verified_steps': ['source', 'build']}
    assert recovery_plan(report)['next_action'] == 'test'


def test_no_unrecorded_verified_stage():
    with pytest.raises(ValueError):
        recovery_plan({'recorded_steps': [], 'verified_steps': ['source']})


@pytest.mark.parametrize('steps', [[], {'unknown': {'x': 1}}, {'build': True}, {'test': {}}])
def test_corrupt_state_not_rewritten(job, steps):
    data = state(job)
    data['steps'] = steps
    target = job / 'job-state.json'
    write(target, data)
    original = target.read_bytes()
    with pytest.raises(ValueError):
        record(job, 'source', {'commit': 'a' * 40})
    assert target.read_bytes() == original


@pytest.mark.parametrize('name', ['.job-owner.json', 'job-state.json', 'external-owner'])
def test_linked_ledger_rejected(job, name, tmp_path):
    target = job / name if name != 'external-owner' else job.parent / (job.name + '.owner.json')
    if not target.exists():
        write(target, state(job))
    other = tmp_path / 'elsewhere.json'
    other.write_bytes(target.read_bytes())
    target.unlink()
    try:
        target.symlink_to(other)
    except (OSError, NotImplementedError):
        pytest.skip('Symlink creation denied')
    with pytest.raises(ValueError):
        state(job)
    assert other.exists()


def _child(job, operation):
    code = ('import sys\nfrom job_lock import locked\n'
            'with locked(sys.argv[1], operation=sys.argv[2]):\n'
            ' print("LOCKED", flush=True)\n sys.stdin.readline()\n')
    return subprocess.Popen([sys.executable, '-c', code, str(job), operation],
                            cwd=Path(__file__).resolve().parents[1], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def test_active_process_cannot_be_recovered_or_reentered(job):
    proc = _child(job, 'test')
    try:
        assert proc.stdout.readline().strip() == 'LOCKED'
        status = operation_status(job)
        assert status['local_retry_candidate']
        with pytest.raises(ValueError, match='başka bir işlem'):
            recover_local(job, status['marker_sha256'], processes_stopped=True)
        with pytest.raises(ValueError):
            with locked(job):
                pass
    finally:
        proc.communicate('\n', timeout=15)
    assert proc.returncode == 0
    assert not operation_status(job)['marker_present']


@pytest.mark.parametrize('stage', ['test', 'build', 'sign'])
def test_crash_requires_explicit_review_then_invalidates_from_stage(job, stage):
    for step in ('source', 'test', 'build', 'sign'):
        record(job, step, {'evidence': step})
    (job / 'output' / 'candidate.exe').write_bytes(b'preserved')
    proc = _child(job, stage)
    try:
        assert proc.stdout.readline().strip() == 'LOCKED'
        proc.kill()
        proc.communicate(timeout=15)
    finally:
        if proc.poll() is None:
            proc.kill(); proc.communicate(timeout=15)
    status = operation_status(job)
    assert status['operation'] == stage
    with pytest.raises(ValueError):
        recover_local(job, status['marker_sha256'])
    with pytest.raises(ValueError):
        recover_local(job, '0'*64, processes_stopped=True)
    assert state(job)['steps']['sign']
    result = recover_local(job, status['marker_sha256'], processes_stopped=True)
    assert result['retry_stage'] == stage
    assert result['execution_authorized'] is result['publication_authorized'] is False
    assert set(state(job)['steps']) == set(('source', 'test', 'build')[:{'test': 1, 'build': 2, 'sign': 3}[stage]])
    assert (job / 'output' / 'candidate.exe').read_bytes() == b'preserved'
    with locked(job, operation=stage):
        assert operation_status(job)['marker_present']


@pytest.mark.parametrize('operation', ['draft', 'publish', 'unknown'])
def test_remote_or_unknown_crash_not_recovered(job, operation):
    proc = _child(job, operation)
    try:
        assert proc.stdout.readline().strip() == 'LOCKED'
        proc.kill(); proc.communicate(timeout=15)
    finally:
        if proc.poll() is None:
            proc.kill(); proc.communicate(timeout=15)
    status = operation_status(job)
    with pytest.raises(ValueError):
        recover_local(job, status['marker_sha256'], processes_stopped=True)
    assert operation_status(job) == status


def test_previous_format_lock_is_not_silently_removed(job):
    (job / '.operation.lock').write_text('123')
    status = operation_status(job)
    assert status['marker_present'] and not status['local_retry_candidate']
    with pytest.raises(ValueError):
        recover_local(job, status['marker_sha256'], processes_stopped=True)
    assert (job / '.operation.lock').read_text() == '123'


def test_replaced_marker_not_deleted(job):
    with locked(job):
        (job / '.operation.lock').write_text('other owner')
    assert (job / '.operation.lock').read_text() == 'other owner'


def test_remote_record_blocks_even_local_marker_recovery(job):
    record(job, 'draft', {'plan': {'existing': True}})
    proc = _child(job, 'test')
    try:
        assert proc.stdout.readline().strip() == 'LOCKED'
        proc.kill(); proc.communicate(timeout=15)
    finally:
        if proc.poll() is None:
            proc.kill(); proc.communicate(timeout=15)
    status = operation_status(job)
    with pytest.raises(ValueError, match='Uzak yayın'):
        recover_local(job, status['marker_sha256'], processes_stopped=True)
    assert state(job)['steps']['draft']


def test_resume_cli_is_read_only_even_with_legacy_marker(job, capsys):
    from recovery_cli import main
    marker = job / '.operation.lock'
    marker.write_text('previous process')
    assert main(['resume-review', '--job', str(job)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report['recovery']['next_action'] == 'operation-review'
    assert marker.read_text() == 'previous process'


@pytest.mark.parametrize('result', [1, 'true', None, {}])
def test_queue_does_not_accept_ambiguous_success(tmp_path, result):
    from common_operation_queue import OperationQueue
    queue = OperationQueue(tmp_path / 'queue.json')
    identifier = queue.submit('packpilot', 'test', ['step'])
    queue.start_next()
    with pytest.raises(ValueError):
        queue.advance(identifier, 'step', result)
    assert queue.list()[0]['status'] == 'running'


@pytest.mark.parametrize('exit_code', [False, None, '0', 0.0])
def test_managed_test_requires_actual_zero_exit(job, monkeypatch, exit_code):
    from types import SimpleNamespace
    import common_job_test
    record(job, 'source', {'commit': 'a'*40})
    record(job, 'test', {'old': True})
    monkeypatch.setattr(common_job_test, 'recheck', lambda path: (job, state(job)['owner']))
    monkeypatch.setattr(common_job_test, 'describe', lambda *a: {'commands': [['cargo', 'test']], 'mode': 'cargo'})
    with pytest.raises(RuntimeError):
        common_job_test.execute(job, authorized=True, runner=lambda *a, **k: SimpleNamespace(returncode=exit_code))
    assert set(state(job)['steps']) == {'source'}


def test_non_pytest_worker_cannot_replace_report(job, monkeypatch, tmp_path):
    from types import SimpleNamespace
    import common_job_test
    record(job, 'source', {'commit': 'a'*40})
    monkeypatch.setattr(common_job_test, 'recheck', lambda path: (job, state(job)['owner']))
    monkeypatch.setattr(common_job_test, 'describe', lambda *a: {'commands': [['cargo', 'test']], 'mode': 'cargo'})
    target = tmp_path / 'external-report'
    target.write_text('unchanged')
    def runner(*a, **k):
        try:
            (job / 'tests.xml').symlink_to(target)
        except (OSError, NotImplementedError):
            pytest.skip('Symlink creation denied')
        return SimpleNamespace(returncode=0)
    with pytest.raises(ValueError):
        common_job_test.execute(job, authorized=True, runner=runner)
    assert target.read_text() == 'unchanged'
    assert 'test' not in state(job)['steps']


@pytest.mark.parametrize('exit_code', [False, None, '0', 0.0])
def test_local_build_blocks_ambiguous_test_exit(monkeypatch, exit_code):
    import common_local_build
    from types import SimpleNamespace
    monkeypatch.setattr(common_local_build, 'plan', lambda *a: ['builder'])
    commands = []
    def run(cmd, **kwargs):
        commands.append(cmd)
        return SimpleNamespace(returncode=exit_code)
    with pytest.raises(RuntimeError):
        common_local_build.execute('.', 'x', '1.0.0', '.', authorized=True, runner=run)
    assert commands == [['builder', '--test-only']]


def test_state_writers_use_shared_cross_process_lock(job):
    from process_file_lock import exclusive_state_lock
    from common_job_workspace import _state_lock_path
    # External state lease prevents a cooperating writer from using stale data.
    record(job, 'source', {'commit': 'a'*40})
    code = ('import sys\nfrom common_job_workspace import record\n'
            'print("START", flush=True)\nrecord(sys.argv[1], "test", {"ok": True})\n')
    with exclusive_state_lock(_state_lock_path(job)):
        proc = subprocess.Popen([sys.executable, '-c', code, str(job)],
                                cwd=Path(__file__).resolve().parents[1], stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
        try:
            assert proc.stdout.readline().strip() == 'START'
            with pytest.raises(subprocess.TimeoutExpired):
                proc.wait(timeout=0.2)
            assert set(state(job)['steps']) == {'source'}
        except BaseException:
            proc.kill(); proc.communicate(timeout=15)
            raise
    proc.communicate(timeout=15)
    assert proc.returncode == 0
    assert set(state(job)['steps']) == {'source', 'test'}


def test_release_center_exposes_read_only_recovery_worker():
    root = Path(__file__).resolve().parents[1]
    source = '\n'.join((root / f).read_text(encoding='utf-8') for f in (
        'src/ui/release_center_panel.py', 'packpilot_core/ui/release_center_tabs_mixin.py',
        'packpilot_core/ui/release_center_source_mixin.py'))
    assert 'inspect_job.clicked.connect(self._review_previous_job)' in source
    review = source.split('    def _review_previous_job(self):', 1)[1].split('    def _adopt_previous_job', 1)[0]
    assert "'resume-review', '--job', str(candidate), '--app', app" in review
    assert 'self.host._launch(command' in review
    assert 'recover_local(' not in review and '--authorized' not in review
