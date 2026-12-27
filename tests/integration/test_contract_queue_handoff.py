import copy
import json
from pathlib import Path

import pytest

from build_contracts import DELIVERABLES, resolve_contract
from common_operation_queue import OperationQueue
from contract_queue_bridge import (OPERATION, enqueue_contract, execute_queued_contract,
                                   verified_publishing_handoff)
from release_center_jobs import list_contract_handoffs

CAPABILITIES = {'full': True, 'delta': True, 'patch_exe': False}


def _contract(mode='delta'):
    return resolve_contract(mode, CAPABILITIES, app_id='tr.example.app',
                            base_version='1.0.0', target_version='1.0.1')


def _setup(tmp_path, mode='delta'):
    queue = OperationQueue(tmp_path / 'queue.json')
    receipts = tmp_path / 'receipts'
    outputs = tmp_path / 'artifacts'
    outputs.mkdir()
    called = []
    def producer(contract):
        called.append('produce')
        result = {}
        for role in DELIVERABLES['delta']:
            path = outputs / (role + '.bin')
            path.write_bytes((contract.app_id + ':' + role).encode())
            result[role] = path
        return result
    def verifier(contract, assets):
        called.append('verify')
        return contract.app_id == 'tr.example.app' and set(assets) == set(DELIVERABLES['delta'])
    job_id = enqueue_contract(queue, _contract(mode))
    return queue, receipts, outputs, job_id, {'delta': producer}, {'delta': verifier}, called


def test_contract_queue_to_release_center_read_only(tmp_path):
    q, r, o, jid, producers, verifiers, called = _setup(tmp_path)
    assert q.list()[0]['contract_job']['contract']['requested_mode'] == 'delta'
    assert execute_queued_contract(q, r, producers=producers, verifiers=verifiers) == jid
    assert q.list()[0]['status'] == 'completed'
    assert called == ['produce', 'verify']
    handoff = verified_publishing_handoff(q, r, jid, verifiers=verifiers)
    assert handoff['publishable'] is False
    assert handoff['contract']['effective'] == 'DELTA_ONLY'
    assert 'setup-exe' not in handoff['assets']
    listing = list_contract_handoffs(q, r, verifiers=verifiers)
    assert len(listing) == 1 and listing[0]['id'] == jid
    assert listing[0]['publishable'] is False


def test_changed_settings_do_not_change_queued_contract(tmp_path):
    q, r, o, jid, producers, verifiers, called = _setup(tmp_path)
    assert _contract('full').effective == 'FULL_SETUP'
    execute_queued_contract(q, r, producers=producers, verifiers=verifiers)
    assert verified_publishing_handoff(q, r, jid, verifiers=verifiers)['contract']['requested_mode'] == 'delta'


def test_queued_contract_tamper_fails_without_producing(tmp_path):
    q, r, o, jid, producers, verifiers, called = _setup(tmp_path)
    record = json.loads(q.path.read_text())
    record['jobs'][0]['contract_job']['contract']['target_version'] = '1.0.9'
    q.path.write_text(json.dumps(record))
    with pytest.raises(ValueError):
        execute_queued_contract(q, r, producers=producers, verifiers=verifiers)
    assert called == []
    assert q.list()[0]['status'] == 'failed'


def test_no_unknown_operation_taken_by_contract_worker(tmp_path):
    q = OperationQueue(tmp_path/'queue.json')
    other = q.submit('other', 'test', ['stage'])
    jid = enqueue_contract(q, _contract())
    assert execute_queued_contract(q, tmp_path/'receipts', producers={}, verifiers={}) is None
    assert [x['status'] for x in q.list()] == ['queued','queued']
    assert q.start_next()['id'] == other


def test_missing_verifier_fails_without_publishing_receipt(tmp_path):
    q, r, o, jid, producers, verifiers, called = _setup(tmp_path)
    with pytest.raises(ValueError):
        execute_queued_contract(q, r, producers=producers, verifiers={})
    assert called == [] and q.list()[0]['status'] == 'failed'
    assert not r.exists()


def test_modified_output_blocked_in_release_center(tmp_path):
    q, r, o, jid, producers, verifiers, called = _setup(tmp_path)
    execute_queued_contract(q, r, producers=producers, verifiers=verifiers)
    (o/'delta-zip.bin').write_bytes(b'changed')
    with pytest.raises(ValueError):
        verified_publishing_handoff(q, r, jid, verifiers=verifiers)
    assert list_contract_handoffs(q, r, verifiers=verifiers) == []


def test_modified_receipt_blocked(tmp_path):
    q, r, o, jid, producers, verifiers, called = _setup(tmp_path)
    execute_queued_contract(q, r, producers=producers, verifiers=verifiers)
    path = r / ('contract-' + jid + '.json')
    receipt = json.loads(path.read_text())
    receipt['workflow_result']['publishable'] = True
    path.write_text(json.dumps(receipt))
    with pytest.raises(ValueError):
        verified_publishing_handoff(q, r, jid, verifiers=verifiers)


def test_release_center_requires_independent_verifier(tmp_path):
    q, r, o, jid, producers, verifiers, called = _setup(tmp_path)
    execute_queued_contract(q, r, producers=producers, verifiers=verifiers)
    with pytest.raises(ValueError):
        verified_publishing_handoff(q, r, jid, verifiers={})
    assert list_contract_handoffs(q, r, verifiers={}) == []


def test_unfinished_queue_not_offered_for_publication(tmp_path):
    q, r, o, jid, producers, verifiers, called = _setup(tmp_path)
    with pytest.raises(ValueError):
        verified_publishing_handoff(q, r, jid, verifiers=verifiers)
    assert list_contract_handoffs(q, r, verifiers=verifiers) == []


def test_recovered_running_job_not_automatically_replayed(tmp_path):
    q, r, o, jid, producers, verifiers, called = _setup(tmp_path)
    assert q.start_next_if(OPERATION)['id'] == jid
    assert q.recover_interrupted() == 1
    assert execute_queued_contract(q, r, producers=producers, verifiers=verifiers) is None
    assert called == [] and q.list()[0]['status'] == 'interrupted'


def test_queue_rejects_contract_without_frozen_identity(tmp_path):
    q = OperationQueue(tmp_path/'queue.json')
    with pytest.raises(ValueError):
        q.submit('tr.example.app', OPERATION, ('contract-execute',))


def test_forced_delta_never_invokes_setup_producer(tmp_path):
    q, r, o, jid, producers, verifiers, called = _setup(tmp_path)
    setup_called=[]
    producers['full'] = lambda c: setup_called.append('full')
    execute_queued_contract(q, r, producers=producers, verifiers=verifiers)
    assert setup_called == []


def test_real_signed_delta_through_queue(tmp_path):
    from tests.security.test_signed_delivery_delta import ctx
    from contract_workflow_executor import verified_delta_adapters
    inputs = ctx.__wrapped__(tmp_path)
    from delivery_output_engine import resolve_verified_build_contract
    # Test contract uses the verified app identity and versions from real fixture.
    contract = resolve_contract('delta', CAPABILITIES, app_id=inputs['app_id'],
                                base_version=inputs['base_version'],
                                target_version=inputs['target_version'])
    q = OperationQueue(tmp_path/'queue.json')
    jid = enqueue_contract(q, contract)
    produce, verify = verified_delta_adapters(inputs)
    receipts = tmp_path/'receipts'
    execute_queued_contract(q, receipts, producers={'delta':produce}, verifiers={'delta':verify})
    candidate = verified_publishing_handoff(q, receipts, jid, verifiers={'delta':verify})
    assert candidate['publishable'] is False
    assert set(candidate['assets']) == set(DELIVERABLES['delta'])
