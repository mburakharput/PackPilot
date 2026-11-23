from types import SimpleNamespace
import pytest


@pytest.fixture(autouse=True)
def registered_test_project(tmp_path, monkeypatch):
    import project_registry
    import queue_local_runner
    from recovery_storage import write
    registry = tmp_path / "projects.json"
    write(registry, {"schema": 1, "projects": [dict(
        id="mizansen", name="mizansen", repository="owner/mizansen",
        source_type="github", kind="windows", enabled=True)]})
    monkeypatch.setattr(project_registry, "registry_path", lambda: registry)
    monkeypatch.setattr(queue_local_runner, "registry_path", lambda: registry)

from common_operation_queue import OperationQueue
from queue_local_runner import local_callback, progress_event, registered_operations


def test_progress_milestones_only_recognize_known_stages():
    assert progress_event('[1] Kaynakları GitHub’dan al / güncelle', True)[0] == 5
    assert progress_event('[2] Kaynakları ve sürümü doğrula', True)[0] == 30
    assert progress_event('[3] Yerel test paketini oluştur', True)[0] == 55
    assert progress_event('SHA-256: abc', True)[0] == 95
    assert progress_event('[3] Yerel test paketini oluştur', False) is None
    assert progress_event('[9] Yerel test paketini oluştur', True) is None


def test_queue_progress_monotone_and_complete(tmp_path):
    q = OperationQueue(tmp_path / 'queue.json')
    id = q.submit('mizansen', 'source-check', ['source-and-version-check'])
    q.start_next()
    q.update_progress(id, 5, 'Kaynak alınıyor')
    with pytest.raises(ValueError):
        q.update_progress(id, 2, 'Geriye')
    with pytest.raises(ValueError):
        q.update_progress(id, 100, 'Sahte tamamlandı')
    assert q.list()[0]['progress'] == 5
    q.advance(id, 'source-and-version-check', True)
    assert q.list()[0]['progress'] == 100
    with pytest.raises(ValueError):
        q.update_progress(id, 99, 'Geç')


def test_workflow_stdout_drives_queue_progress(tmp_path):
    q = OperationQueue(tmp_path / 'queue.json')
    q.submit('mizansen', 'source-check', ['source-and-version-check'])
    def fake(job, stage):
        return local_callback(job, stage, runner=lambda *a, **k: SimpleNamespace(
            stdout='[1] Kaynakları GitHub’dan al / güncelle\n[2] Kaynakları ve sürümü doğrula', returncode=0),
            progress=lambda pct, label: q.update_progress(job['id'], pct, label))
    q.run_next({'source-check': fake})
    assert q.list()[0]['status'] == 'completed'
    assert q.list()[0]['progress'] == 100


def test_failed_workflow_does_not_claim_completion(tmp_path):
    q = OperationQueue(tmp_path / 'queue.json')
    q.submit('mizansen', 'source-check', ['source-and-version-check'])
    def fake(job, stage):
        return local_callback(job, stage, runner=lambda *a, **k: SimpleNamespace(
            stdout='[1] Kaynakları GitHub’dan al / güncelle', returncode=7),
            progress=lambda pct, label: q.update_progress(job['id'], pct, label))
    q.run_next({'source-check': fake})
    assert q.list()[0]['status'] == 'failed'
    assert q.list()[0]['progress'] == 5
