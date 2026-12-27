"""Recorded receipt directory: discovery is a suggestion, not signing authority."""
import pytest
from common_operation_queue import OperationQueue
from build_contracts import resolve_contract, DELIVERABLES
from contract_queue_bridge import enqueue_contract, execute_queued_contract
from contract_delta_job_discovery import discover_delta_draft_jobs


def _job(tmp_path, *, recorded=True):
    q = OperationQueue(tmp_path / 'queue.json')
    receipts = tmp_path / 'receipts'
    receipts.mkdir()
    out = tmp_path / 'out'
    out.mkdir()
    c = resolve_contract('delta', {'delta': True, 'full': True, 'patch_exe': False},
                         app_id='tr.example.app', base_version='1.0.0', target_version='1.0.1')
    jid = enqueue_contract(q, c, receipt_directory=receipts if recorded else None)
    def produce(_):
        files = {}
        for role in DELIVERABLES['delta']:
            p = out / (role + '.dat')
            p.write_bytes(role.encode())
            files[role] = p
        return files
    execute_queued_contract(q, receipts, producers={'delta': produce},
                            verifiers={'delta': lambda *_: True})
    return q, receipts, jid


def test_recorded_receipt_discovered_without_directory(tmp_path):
    q, receipts, jid = _job(tmp_path)
    rows = discover_delta_draft_jobs(q.path, app_id='tr.example.app')
    assert len(rows) == 1
    assert rows[0]['job_id'] == jid
    assert rows[0]['receipt_dir'] == str(receipts.resolve())


def test_legacy_receipt_requires_explicit_directory(tmp_path):
    q, receipts, jid = _job(tmp_path, recorded=False)
    assert discover_delta_draft_jobs(q.path, app_id='tr.example.app') == []
    assert discover_delta_draft_jobs(q.path, receipts, app_id='tr.example.app')[0]['job_id'] == jid


def test_wrong_receipt_directory_rejected(tmp_path):
    q, receipts, _ = _job(tmp_path)
    other = tmp_path / 'other'
    other.mkdir()
    assert discover_delta_draft_jobs(q.path, other, app_id='tr.example.app') == []


def test_queue_execution_refuses_receipt_redirect(tmp_path):
    q = OperationQueue(tmp_path / 'queue.json')
    expected = tmp_path / 'expected'; expected.mkdir()
    actual = tmp_path / 'actual'; actual.mkdir()
    c = resolve_contract('delta', {'delta': True, 'full': True, 'patch_exe': False},
                         app_id='tr.example.app', base_version='1.0.0', target_version='1.0.1')
    enqueue_contract(q, c, receipt_directory=expected)
    with pytest.raises(ValueError, match='makbuz klasöründen'):
        execute_queued_contract(q, actual, producers={}, verifiers={})
    assert not list(actual.iterdir())


def test_unrelated_queue_operation_cannot_record_receipt(tmp_path):
    q = OperationQueue(tmp_path / 'queue.json')
    with pytest.raises(ValueError):
        q.submit('app', 'scan', ['scan'], receipt_directory=tmp_path)
