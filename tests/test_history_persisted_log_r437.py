import pytest
from operation_history import OperationHistory
from common_operation_queue import OperationQueue


def test_failed_main_job_persists_diagnostics_after_reopen(tmp_path):
    queue = OperationQueue(tmp_path / 'queue.json')
    job = queue.record_external_result('generic-project', 'main-local-test-package', False,
                                       ['source', 'test', 'build', 'sign'])
    history = OperationHistory(queue.path)
    history.record_log(job, ['source ok', 'PAKET_HATASI=Test failed in stage 2', 'SIGNING_NOT_STARTED'])
    reopened = OperationHistory(queue.path)
    assert 'Test failed in stage 2' in reopened.read_log(job)
    assert reopened.evidence(job) == []


def test_log_secret_mask_and_id_validation(tmp_path):
    queue = OperationQueue(tmp_path / 'queue.json')
    job = queue.record_external_result('generic-project', 'main-local-test-package', False, ['test'])
    h = OperationHistory(queue.path)
    h.record_log(job, ['password=private-password', 'Authorization: Bearer secret-value', 'normal diagnostics'])
    text = h.read_log(job)
    assert 'private-password' not in text and 'secret-value' not in text
    assert 'normal diagnostics' in text
    with pytest.raises(ValueError):
        h.read_log('../../bad')
    with pytest.raises(ValueError):
        h.record_log('a'*32, ['not a job'])


def test_large_log_is_bounded_and_tail_preserved(tmp_path):
    q = OperationQueue(tmp_path / 'queue.json')
    job = q.record_external_result('app', 'main-local-test-package', False, ['test'])
    h = OperationHistory(q.path)
    h.record_log(job, ['a' * 1000] * 2500 + ['LAST_ERROR=important'])
    result = h.read_log(job)
    assert result.startswith('[Günlük uzunluğu sınırı:')
    assert result.endswith('LAST_ERROR=important')


def test_history_ui_exposes_log_and_copy():
    from pathlib import Path
    source = (Path(__file__).resolve().parents[1]/'src/ui/operation_history_dialog.py').read_text(encoding='utf-8')
    assert 'self.history.read_log' in source
    assert 'self.copy_selected_log' in source
