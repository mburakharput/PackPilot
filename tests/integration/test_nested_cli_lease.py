"""Direct entry points share the same job lease; UI recovery remains explicit."""
from contextlib import ExitStack
from pathlib import Path
from threading import Thread
import json
import subprocess
import sys

import pytest

from common_job_workspace import create, record, state, cleanup
from job_lock import locked, operation_scope, operation_status, local_recovery_arguments


@pytest.fixture
def job(tmp_path):
    return create(tmp_path / 'Jobs', 'packpilot', '1.3.24')


def test_nested_stage_joins_existing_cli_lease(job):
    with locked(job, operation='draft'):
        before = operation_status(job)
        with operation_scope(job, operation='sign'):
            assert operation_status(job) == before
        assert operation_status(job) == before
    assert not operation_status(job)['marker_present']


def test_nested_stage_checks_exact_marker(job):
    with locked(job, operation='test'):
        marker = job / '.operation.lock'
        marker.write_text('replaced', encoding='utf-8')
        with pytest.raises(ValueError, match='değişti'):
            with operation_scope(job, operation='test'):
                pytest.fail('changed marker must not be reused')
    assert marker.read_text() == 'replaced'


def test_other_thread_cannot_join_lease(job):
    errors = []
    def compete():
        try:
            with operation_scope(job, operation='test'):
                errors.append('entered')
        except ValueError:
            errors.append('blocked')
    with locked(job, operation='test'):
        worker = Thread(target=compete)
        worker.start(); worker.join(timeout=5)
        assert not worker.is_alive()
        assert errors == ['blocked']


def test_different_job_does_not_share_lease(job):
    other = create(job.parent, 'packpilot', '1.3.25')
    with locked(job, operation='test'):
        with operation_scope(other, operation='build'):
            assert operation_status(other)['operation'] == 'build'
            assert operation_status(job)['operation'] == 'test'
        assert not operation_status(other)['marker_present']


@pytest.mark.parametrize('entry', ['test', 'build', 'sign', 'draft', 'publish', 'cleanup', 'resource-delta'])
def test_direct_mutations_blocked_before_work(job, monkeypatch, entry):
    import common_job_test, common_job_build, common_job_sign, common_release_job
    from workflow import _reject_registered_legacy_route
    monkeypatch.setattr('workflow._reject_registered_legacy_route', lambda app: None)
    record(job, 'build', {'receipt': {'kind': 'windows'}, 'artifact': 'candidate.exe'})
    original = state(job)
    monkeypatch.setattr(common_job_test, 'recheck', lambda *a: pytest.fail('test ran'))
    monkeypatch.setattr(common_job_build, 'recheck', lambda *a: pytest.fail('build ran'))
    monkeypatch.setattr(common_job_sign, 'sign', lambda *a: pytest.fail('sign ran'))
    monkeypatch.setattr(common_release_job, 'create', lambda *a, **kw: pytest.fail('draft ran'))
    monkeypatch.setattr(common_release_job, 'publish', lambda *a, **kw: pytest.fail('publish ran'))
    cmd = ('from job_lock import locked\nimport sys\n'
           'with locked(sys.argv[1], operation="test"):\n'
           ' print("ready", flush=True)\n sys.stdin.readline()\n')
    proc = subprocess.Popen([sys.executable, '-c', cmd, str(job)], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                            cwd=Path(__file__).resolve().parents[2])
    try:
        assert proc.stdout.readline().strip() == 'ready'
        calls = {'test': lambda: common_job_test.execute(job, authorized=True),
                 'build': lambda: common_job_build.execute(job, authorized=True),
                 'sign': lambda: common_job_sign.execute(job, None, None),
                 'draft': lambda: common_release_job.draft(job, (), None, authorized=True),
                 'publish': lambda: common_release_job.finalize(job, None, approval=''),
                 'cleanup': lambda: cleanup(job, {}, app='packpilot', version='1.3.24'),
                 'resource-delta': lambda: common_release_job.prepare_resource_delta_assets(
                     job, old_install_root=None, new_install_root=None, base_version='1.0',
                     policy_path=None, signing_key=None)}
        with pytest.raises(ValueError, match='başka bir işlem'):
            calls[entry]()
        assert state(job) == original
    finally:
        proc.communicate('\n', timeout=10)
    assert proc.returncode == 0


def test_generic_build_lease_covers_source_copy_and_delivery(tmp_path):
    from generic_job_evidence import begin, finish, verify_delivery
    from build_receipt import sha256
    from tests.fixtures.pe_structure_fixture import structured_pe
    source = tmp_path / 'input'; source.mkdir(); (source / 'main.py').write_text('pass')
    observed = []
    with ExitStack() as stack:
        ctx = begin(tmp_path / 'Jobs', source, '1.0.0', 'python',
                    {'app_id': 'test.example', 'name': 'Example'}, lease_stack=stack,
                    emit=lambda line: observed.append(operation_status(line.split('=', 1)[1])))
        assert observed[0]['operation'] == 'generic-build:test'
        artifact = tmp_path / 'Example.exe'; artifact.write_bytes(structured_pe())
        receipt = {'schema': 2, 'artifact': artifact.name, 'sha256': sha256(artifact),
                   'source_sha256': ctx['sha256'], 'version': '1.0.0', 'tests_passed': False,
                   'delivery': {'app_id': 'test.example', 'name': 'Example', 'version': '1.0.0', 'format': 'portable'}}
        job = finish(ctx, artifact, receipt, tested=False)
        receipt['managed_job'] = str(job)
        with pytest.raises(ValueError, match='işlem kilidini'):
            verify_delivery(artifact, receipt, required=True)
    assert verify_delivery(artifact, receipt, required=True) == job


def test_generic_operation_is_not_local_retry(job):
    with locked(job, operation='generic-build'):
        assert not operation_status(job)['local_retry_candidate']
        with pytest.raises(ValueError, match='Yalnız'):
            local_recovery_arguments(job, app='packpilot')


def test_ui_recovery_args_are_read_only_and_bind_identity(job):
    with locked(job, operation='build'):
        before = (job / '.operation.lock').read_bytes()
        options = local_recovery_arguments(job, app='packpilot', version='1.3.24')
        assert '--confirm-processes-stopped' not in options
        assert options[options.index('--marker-sha256')+1] == operation_status(job)['marker_sha256']
        assert (job / '.operation.lock').read_bytes() == before
        with pytest.raises(ValueError):
            local_recovery_arguments(job, app='packpilot', version='1.3.25')
        record(job, 'draft', {'remote': True})
        with pytest.raises(ValueError, match='Uzak'):
            local_recovery_arguments(job, app='packpilot')


def test_ui_wires_explicit_recovery_no_default_approval():
    root = Path(__file__).resolve().parents[2]
    source = '\n'.join((root / f).read_text(encoding='utf-8') for f in (
        'src/ui/release_center_panel.py', 'packpilot_core/ui/release_center_tabs_mixin.py',
        'packpilot_core/ui/release_center_source_mixin.py'))
    assert 'recover_job.clicked.connect(self._recover_previous_job)' in source
    method = source.split('    def _recover_previous_job(self):', 1)[1].split('    def _adopt_previous_job', 1)[0]
    assert 'QMessageBox.Yes | QMessageBox.No, QMessageBox.No' in method
    assert "'recover-local-lock', *options, '--confirm-processes-stopped'" in method
