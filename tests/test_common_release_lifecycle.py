from common_operation_queue import OperationQueue
from operation_history import OperationHistory
from common_release_lifecycle import lifecycle, STEPS


def test_empty(tmp_path):
    assert lifecycle(tmp_path / 'queue.json') == []


def test_missing_evidence_never_approves(tmp_path):
    path = tmp_path / 'queue.json'
    queue = OperationQueue(path)
    queue.submit('generic-app', 'source-check', ['source-and-version-check'])
    queue.run_next({'source-check': lambda j, s: True})
    item = lifecycle(path)[0]
    assert item['steps']['Kaynak'] == 'Kaynak kontrolü tamamlandı'
    assert item['steps']['Test'] == 'Bağımsız test kanıtı gerekli'
    assert item['ready_to_publish'] is False
    assert item['approval_granted'] is False
    assert tuple(item['steps']) == STEPS


def test_package_verified_without_sign_or_release(tmp_path):
    path = tmp_path / 'queue.json'
    queue = OperationQueue(path)
    job_id = queue.submit('another-app', 'local-test-package', ['source-check-and-local-package'])
    queue.run_next({'local-test-package': lambda j, s: True})
    file = tmp_path / 'setup.exe'
    file.write_bytes(b'example-test-package')
    OperationHistory(path).record_file(job_id, file)
    item = lifecycle(path)[0]
    assert item['steps']['Paket'] == 'SHA-256 doğrulandı'
    assert 'eksik' in item['steps']['İmza']
    assert item['installation_test_verified'] is False
    file.write_bytes(b'changed')
    assert lifecycle(path)[0]['steps']['Paket'] != 'SHA-256 doğrulandı'


def test_only_selected_app(tmp_path):
    path = tmp_path / 'queue.json'
    q = OperationQueue(path)
    for app in ('first', 'second'):
        q.submit(app, 'tools-check', ['check-tools'])
    assert [item['app'] for item in lifecycle(path, 'second')] == ['second']


def test_lifecycle_panel_is_read_only():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / 'src/ui/release_status_panel_dialog.py').read_text(encoding='utf-8')
    assert 'lifecycle(self.queue_path)' in text
    assert 'for step in STEPS' in text
    assert 'Önerilen sonraki adım' in text
