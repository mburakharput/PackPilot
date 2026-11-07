from types import SimpleNamespace
import pytest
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
    assert '--fresh-workspace' in cmd and '--check-only' in cmd
    assert '--sign-test' not in cmd and '--publish' not in cmd
    assert seen[0][1]['capture_output'] is True


def test_package_restricted_to_verified_builds():
    with pytest.raises(ValueError):
        local_callback({'app': 'video-rip-studio', 'operation': 'local-test-package'},
                       'source-check-and-local-package')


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
    assert queue.list()[0]['status'] == 'completed'
