"""Opt-in queue reuse: no source proof, no cached skip; queue still commits separately."""
import pytest
from build_contracts import DELIVERABLES, resolve_contract
from common_operation_queue import OperationQueue
from contract_queue_bridge import enqueue_contract, execute_queued_contract, verified_publishing_handoff
from workflow_substep_journal import SubstepLedger, observe_contract_stage_event


def test_reuse_only_with_verified_source_and_independent_recheck(tmp_path):
    queue = OperationQueue(tmp_path / 'queue.json')
    receipts = tmp_path / 'receipts'
    receipts.mkdir()
    contract = resolve_contract('delta', {'full': True, 'delta': True, 'patch_exe': False},
                                app_id='tr.example.app', base_version='1.0.0', target_version='1.0.1')
    calls, ledger = [], SubstepLedger()
    def producer(_):
        calls.append('produce')
        result = {}
        for role in DELIVERABLES['delta']:
            f = tmp_path / (role + '.bin')
            f.write_bytes(role.encode())
            result[role] = f
        return result
    def verifier(_, files):
        calls.append('verify')
        return all(p.exists() for p in files.values())
    events = []
    def observer(event):
        events.append(event['stage'])
        observe_contract_stage_event(ledger, event)
    kwargs = dict(producers={'delta': producer}, verifiers={'delta': verifier},
                  allow_verified_reuse=True, verified_source_sha256='a'*64, on_stage=observer)
    first = enqueue_contract(queue, contract, receipt_directory=receipts)
    assert execute_queued_contract(queue, receipts, **kwargs) == first
    assert calls == ['produce', 'verify']
    assert ledger.events[('expert-build', 'run')][0] == 'Tamamlandı'
    ledger = SubstepLedger()
    events.clear()
    second = enqueue_contract(queue, contract, receipt_directory=receipts)
    assert execute_queued_contract(queue, receipts, **kwargs) == second
    assert calls == ['produce', 'verify', 'verify']
    assert events == ['queue-started', 'verified-reuse', 'queue-committed']
    assert ledger.events[('expert-build', 'run')][0] == 'Tamamlandı'
    assert verified_publishing_handoff(queue, receipts, second, verifiers={'delta': verifier})['publishable'] is False
    # Mutated output makes the next job produce again.
    (tmp_path / (DELIVERABLES['delta'][0]+'.bin')).write_bytes(b'tamper')
    third = enqueue_contract(queue, contract, receipt_directory=receipts)
    execute_queued_contract(queue, receipts, **kwargs)
    assert calls.count('produce') == 2


def test_unverified_source_cannot_consume_queue(tmp_path):
    q = OperationQueue(tmp_path / 'queue.json')
    contract = resolve_contract('delta', {'full': True, 'delta': True, 'patch_exe': False},
                                app_id='tr.example.app', base_version='1.0.0', target_version='1.0.1')
    enqueue_contract(q, contract)
    with pytest.raises(ValueError, match='kaynak SHA-256'):
        execute_queued_contract(q, tmp_path/'receipts', producers={}, verifiers={}, allow_verified_reuse=True)
    assert q.list()[0]['status'] == 'queued'


def test_default_queue_path_does_not_create_reuse_receipts(tmp_path):
    q = OperationQueue(tmp_path / 'queue.json')
    contract = resolve_contract('delta', {'full': True, 'delta': True, 'patch_exe': False},
                                app_id='tr.example.app', base_version='1.0.0', target_version='1.0.1')
    enqueue_contract(q, contract)
    def producer(_):
        out = {}
        for role in DELIVERABLES['delta']:
            f = tmp_path / (role + '.bin')
            f.write_bytes(role.encode())
            out[role] = f
        return out
    execute_queued_contract(q, tmp_path/'receipts', producers={'delta': producer},
                            verifiers={'delta': lambda *_: True})
    assert not list((tmp_path/'receipts').glob('verified-output-*'))
