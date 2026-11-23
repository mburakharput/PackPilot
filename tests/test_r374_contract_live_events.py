"""Contract queue forwards genuine events without creating publication authority."""
from build_contracts import resolve_contract, DELIVERABLES
from common_operation_queue import OperationQueue
from contract_queue_bridge import enqueue_contract, execute_queued_contract
from contract_execution_router import run_verified_delivery
from workflow_substep_journal import SubstepLedger, observe_contract_stage_event


def test_queue_stage_stream_is_real_and_ordered(tmp_path):
    contract = resolve_contract('delta', {'full': True, 'delta': True, 'patch_exe': False},
                                app_id='tr.example.app', base_version='1.0.0', target_version='1.0.1')
    queue = OperationQueue(tmp_path / 'queue.json')
    job_id = enqueue_contract(queue, contract)
    events, calls = [], []
    ledger = SubstepLedger()
    def producer(_):
        calls.append('produce')
        result = {}
        for role in DELIVERABLES['delta']:
            path = tmp_path / (role + '.dat')
            path.write_bytes(role.encode())
            result[role] = path
        return result
    def verifier(_, outputs):
        calls.append('verify')
        return all(p.read_bytes() == role.encode() for role, p in outputs.items())
    def received(event):
        events.append(dict(event))
        observe_contract_stage_event(ledger, event)
    assert execute_queued_contract(queue, tmp_path / 'receipts',
                                   producers={'delta': producer}, verifiers={'delta': verifier},
                                   on_stage=received) == job_id
    assert [e['stage'] for e in events] == [
        'queue-started', 'contract-check', 'producing', 'produce', 'verifying', 'cryptographic-verification',
        'output-receipt', 'local-handoff', 'queue-committed']
    assert calls == ['produce', 'verify']
    assert ledger.events[('expert-build', 'output')][0] == 'Tamamlandı'
    assert not any(route in ('expert-sign', 'expert-release') for route, key in ledger.events)


def test_failed_verifier_does_not_mark_success(tmp_path):
    contract = resolve_contract('delta', {'full': True, 'delta': True, 'patch_exe': False},
                                app_id='tr.example.app', base_version='1.0.0', target_version='1.0.1')
    q = OperationQueue(tmp_path/'queue.json')
    enqueue_contract(q, contract)
    ledger = SubstepLedger()
    def produce(_):
        result = {}
        for role in DELIVERABLES['delta']:
            path = tmp_path / role
            path.write_bytes(b'bad')
            result[role] = path
        return result
    import pytest
    with pytest.raises(ValueError):
        execute_queued_contract(q, tmp_path/'receipts', producers={'delta': produce},
                                verifiers={'delta': lambda *_: False},
                                on_stage=lambda e: observe_contract_stage_event(ledger, e))
    assert ledger.events[('expert-build', 'run')][0] == 'Başarısız'
    assert ('expert-build', 'output') not in ledger.events
    assert not (tmp_path/'receipts').exists()


def test_display_adapter_ignores_forged_or_reuse_events():
    ledger = SubstepLedger()
    assert observe_contract_stage_event(ledger, {'stage':'verified-reuse', 'family':None, 'result':'success'}) == ()
    assert observe_contract_stage_event(ledger, {'stage':'cryptographic-verification', 'family':'evil', 'result':'success'}) == ()
    assert observe_contract_stage_event(ledger, 'FINAL_OUTPUT_VERIFIED=1') == ()
    assert ledger.events == {}
