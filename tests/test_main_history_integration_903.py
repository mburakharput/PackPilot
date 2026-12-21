from ui_contract_sources import WINDOW_MIXINS
from pathlib import Path
from common_operation_queue import OperationQueue
from operation_history import OperationHistory


def test_external_result_does_not_consume_pending_jobs(tmp_path):
    queue = OperationQueue(tmp_path / 'queue.json')
    pending = queue.submit('rundows', 'tools-check', ['tools'])
    job_id = queue.record_external_result('rundows', 'main-local-test-package', True,
                                          ['source', 'test', 'package'], 'Tamamlandı')
    items = {job['id']: job for job in queue.list()}
    assert items[pending]['status'] == 'queued'
    assert items[job_id]['status'] == 'completed'
    assert items[job_id]['progress'] == 100


def test_main_artifact_can_be_evidenced_and_verified(tmp_path):
    queue = OperationQueue(tmp_path / 'queue.json')
    package = tmp_path / 'RunDows-Setup.exe'
    package.write_bytes(b'example test artifact')
    job = queue.record_external_result('rundows', 'main-local-test-package', True, ['package'])
    history = OperationHistory(queue.path)
    entry = history.record_file(job, package)
    assert history.verify_file(entry)
    package.write_bytes(b'modified')
    assert not history.verify_file(entry)


def test_failed_workflow_cannot_receive_file_evidence(tmp_path):
    queue = OperationQueue(tmp_path / 'queue.json')
    job = queue.record_external_result('rundows', 'main-local-test-package', False, ['package'], error='compile failed')
    package = tmp_path / 'failed.exe'
    package.write_bytes(b'failed')
    try:
        OperationHistory(queue.path).record_file(job, package)
    except ValueError:
        pass
    else:
        assert False, 'A failed job must not accept completed artifact evidence'


def test_failed_workflow_persists_retry_workspace_location(tmp_path):
    queue_path = tmp_path / 'queue.json'
    queue = OperationQueue(queue_path)
    workspace = str(tmp_path / 'PaketlemeMerkezi-failed')
    job_id = queue.record_external_result(
        'rundows', 'main-local-test-package', False, ['source-check', 'tests', 'package'],
        detail='Yeniden deneme alanı: ' + workspace, error='Hata (kod 1)')
    reopened = OperationQueue(queue_path).list()
    job = next(item for item in reopened if item['id'] == job_id)
    assert job['status'] == 'failed'
    assert job['detail'].endswith(workspace)


def test_settings_target_is_real_settings_page():
    text = "\n".join(
        (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', *WINDOW_MIXINS, 'src/runner/worker_event_handlers.py')
    )
    segment = text.split('    def _open_settings(self):')[1].split('    def _settings_form_values', 1)[0]
    assert 'self.stage_stack.indexOf(self.settings_page)' in segment
    assert 'len(self.stage_panels) - 1' not in segment


def test_main_workflow_saves_a_retained_retry_workspace_in_job_detail():
    from worker_result_details import prepare_history_details
    details, stages = prepare_history_details(
        ['Başarısız çalışma alanı yeniden deneme için korundu: C:/retry'], [], is_source=False)
    assert 'Yeniden deneme alanı: C:/retry' in details
    assert stages == ['source-check', 'tests', 'package']


def test_main_workflow_persists_workspace_cleanup_status_and_path():
    from worker_result_details import prepare_history_details
    details, _ = prepare_history_details(
        ['WORKSPACE_CLEANUP=failed; workspace path: C:/failed; reason: locked'], [], is_source=False)
    assert 'Geçici çalışma alanı temizliği: failed' in details
    assert 'Temizlik başarısız çalışma alanı: C:/failed' in details


def test_main_workflow_persists_verified_github_commit_in_job_detail():
    from worker_result_details import prepare_history_details
    details, _ = prepare_history_details(
        ['GitHub commit doğrulandı: abc123'], [], is_source=True)
    assert 'Kaynak commit: abc123' in details


def test_main_workflow_attaches_local_source_receipt_to_persistent_job():
    text = "\n".join(
        (Path(__file__).resolve().parents[1] / filename).read_text(encoding="utf-8-sig")
        for filename in ('main.py', *WINDOW_MIXINS, 'src/runner/worker_event_handlers.py')
    )
    assert 'source_receipt = getattr(self, \'_local_source_receipt\', None)' in text
    assert 'source_evidence=source_receipt' in text
