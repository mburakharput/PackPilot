from types import SimpleNamespace
import pytest


@pytest.fixture(autouse=True)
def registered_test_projects(tmp_path, monkeypatch):
    """Use isolated user-owned project records, never a historical built-in catalog."""
    import project_registry
    import queue_local_runner
    from recovery_storage import write
    registry = tmp_path / "projects.json"
    projects = [dict(id=slug, name=slug, repository=f"owner/{slug}",
                     source_type="github", kind="windows", enabled=True,
                     version="1.2.3", publisher="Example Publisher")
                for slug in ("mizansen", "rundows", "izrota", "video-rip-studio")]
    write(registry, {"schema": 1, "projects": projects})
    monkeypatch.setattr(project_registry, "registry_path", lambda: registry)
    monkeypatch.setattr(queue_local_runner, "registry_path", lambda: registry)

from common_operation_queue import OperationQueue
from queue_local_runner import local_callback, registered_operations


def test_source_check_uses_temporary_checkout_and_no_publish(tmp_path):
    seen = []
    def runner(cmd, **kw):
        seen.append((cmd, kw))
        return SimpleNamespace(returncode=0)
    assert local_callback({'app': 'mizansen', 'operation': 'source-check'},
                          'source-and-version-check', runner=runner)
    cmd = seen[0][0]
    assert '--github' in cmd and '--inspect-only' in cmd
    assert '--sign-test' not in cmd and '--publish' not in cmd
    assert seen[0][1]['capture_output'] is True


def test_package_restricted_to_verified_builds():
    # Even a successful process exit cannot authorize a package without
    # immutable source/test and build receipts. Never run a live subprocess.
    with pytest.raises((ValueError, RuntimeError)):
        local_callback({'app': 'video-rip-studio', 'operation': 'local-test-package'},
                       'source-check-and-local-package',
                       runner=lambda *a, **kw: SimpleNamespace(returncode=0, stdout=''))


def test_unknown_app_stage_and_operation_are_rejected():
    for job, stage in [({'app': 'bad', 'operation': 'source-check'}, 'source-and-version-check'),
                       ({'app': 'mizansen', 'operation': 'unexpected'}, 'source-and-version-check'),
                       ({'app': 'mizansen', 'operation': 'source-check'}, 'publish')]:
        with pytest.raises(ValueError):
            local_callback(job, stage)


def test_nonzero_exit_blocks_queue(monkeypatch, tmp_path):
    import queue_local_runner
    monkeypatch.setattr(queue_local_runner.subprocess, 'run',
                        lambda *a, **kw: SimpleNamespace(returncode=8))
    queue = OperationQueue(tmp_path / 'queue.json')
    queue.submit('rundows', 'local-test-package', ['source-check-and-local-package'])
    queue.run_next(registered_operations())
    assert queue.list()[0]['status'] == 'failed'
    assert 'çıkış kodu 8' in queue.list()[0]['error']


def test_successful_queue_package(monkeypatch, tmp_path):
    import queue_local_runner
    monkeypatch.setattr(queue_local_runner.subprocess, 'run',
                        lambda *a, **kw: SimpleNamespace(returncode=0))
    queue = OperationQueue(tmp_path / 'queue.json')
    queue.submit('izrota', 'local-test-package', ['source-check-and-local-package'])
    queue.run_next(registered_operations())
    # A fake zero exit code is not enough: the package must include a verified
    # receipt, pinned source commit and test evidence.
    assert queue.list()[0]['status'] == 'failed'
    assert 'doğrulan' in queue.list()[0]['error'].lower() or 'commit' in queue.list()[0]['error'].lower()
