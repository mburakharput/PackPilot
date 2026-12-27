"""r381: terminal queue failures are visible; a real producer retry resets evidence."""
import pytest
from workflow_substep_journal import SubstepLedger, observe_contract_stage_event
from build_contracts import resolve_contract, DELIVERABLES
from contract_queue_bridge import enqueue_contract, execute_queued_contract
from common_operation_queue import OperationQueue


def emit(ledger, stage, family=None, result='success'):
    return observe_contract_stage_event(ledger, {'stage': stage, 'family': family, 'result': result})


def test_explicit_new_producer_attempt_can_succeed_after_failure():
    ledger = SubstepLedger()
    emit(ledger, 'producing', 'delta', 'running')
    emit(ledger, 'failed', 'delta', 'failed')
    assert ledger.events[('expert-build', 'run')][0] == 'Başarısız'
    assert emit(ledger, 'queue-committed') == ()
    emit(ledger, 'producing', 'delta', 'running')
    assert ledger.events[('expert-build', 'run')][0] == 'Çalışıyor'
    emit(ledger, 'local-handoff')
    emit(ledger, 'queue-committed')
    assert ledger.events[('expert-build', 'receipt')][0] == 'Tamamlandı'


def test_heartbeat_is_not_retry_and_retry_invalidates_old_outputs():
    ledger = SubstepLedger()
    emit(ledger, 'queue-committed')
    assert ledger.events[('expert-build', 'output')][0] == 'Tamamlandı'
    emit(ledger, 'producing', 'full', 'running')
    assert ('expert-build', 'output') not in ledger.events
    assert ('expert-build', 'receipt') not in ledger.events
    emit(ledger, 'failed', 'full', 'failed')
    emit(ledger, 'verifying', 'full', 'running')
    assert ledger.events[('expert-build', 'run')][0] == 'Başarısız'


def test_failed_queue_receipt_sets_real_error_event(tmp_path, monkeypatch):
    import contract_queue_bridge as bridge
    from contract_workflow_executor import ContractExecutionError
    contract = resolve_contract('delta', {'full': True, 'delta': True, 'patch_exe': False},
                                app_id='tr.example.app', base_version='1.0.0', target_version='1.0.1')
    q = OperationQueue(tmp_path / 'queue.json')
    enqueue_contract(q, contract)
    ledger = SubstepLedger()
    def producer(_):
        result = {}
        for role in DELIVERABLES['delta']:
            target = tmp_path / (role + '.bin')
            target.write_bytes(role.encode())
            result[role] = target
        return result
    def fail_receipt(*args, **kwargs):
        raise OSError('write failure')
    monkeypatch.setattr(bridge, '_write_atomic', fail_receipt)
    with pytest.raises(OSError, match='write failure'):
        execute_queued_contract(q, tmp_path / 'receipts', producers={'delta': producer},
                                verifiers={'delta': lambda *_: True},
                                on_stage=lambda e: observe_contract_stage_event(ledger, e))
    assert ledger.events[('expert-build', 'run')][0] == 'Başarısız'
    assert ('expert-build', 'receipt') not in ledger.events
    assert ('expert-build', 'output') not in ledger.events
    assert not any(j['status'] == 'completed' for j in q.list())
