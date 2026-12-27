import pytest
from pathlib import Path
from common_operation_queue import OperationQueue
from contract_execution_router import (enqueue_verified_delivery,
    run_verified_delivery, release_center_verified_candidates)
from contract_queue_bridge import OPERATION
from delivery_mode_policy import MODES
from tests.security.test_signed_delivery_delta import ctx


def _evidence(inputs, *, full=True):
    return {'raw': inputs['capability_raw'],
            'signature': inputs['capability_signature'],
            'public_key': inputs['pinned_public_key'],
            'old_root': inputs['old_root'], 'new_root': inputs['new_root'],
            'installed_updater': inputs['installed_updater'], 'full_available': full}


def _queue(tmp_path):
    return OperationQueue(tmp_path/'queue.json')


def _submit(q, inputs, mode):
    return enqueue_verified_delivery(q, mode, app_id=inputs['app_id'],
        base_version=inputs['base_version'], target_version=inputs['target_version'],
        verification=_evidence(inputs), source={'kind':'computer', 'location': str(inputs['new_root'])})


def test_gui_shared_entry_frozen_delta_and_signed_execution(tmp_path):
    inputs = ctx.__wrapped__(tmp_path)
    q = _queue(tmp_path)
    job_id, contract = _submit(q, inputs, 'delta')
    assert contract['effective'] == 'DELTA_ONLY'
    assert q.list()[0]['contract_job']['contract'] == contract
    assert run_verified_delivery(q, tmp_path/'receipts', delta_inputs=inputs) == job_id
    assert q.list()[0]['status'] == 'completed'
    from contract_workflow_executor import verified_delta_adapters
    _, verify = verified_delta_adapters(inputs)
    records = release_center_verified_candidates(q, tmp_path/'receipts',
                                                   delta_verifier=verify, app_id=inputs['app_id'])
    assert len(records) == 1 and records[0]['publishable'] is False
    assert set(records[0]['asset_roles']) == {'delta-zip', 'delta-manifest', 'delta-signature'}
    assert release_center_verified_candidates(q, tmp_path/'receipts',
               delta_verifier=verify, app_id='other') == []


def test_auto_uses_real_verified_delta_without_full(tmp_path):
    inputs = ctx.__wrapped__(tmp_path)
    q = _queue(tmp_path)
    job_id, record = _submit(q, inputs, 'auto')
    assert record['requested_mode'] == 'auto' and record['effective'] == 'DELTA_ONLY'
    full_calls = []
    def full(c):
        full_calls.append('called')
        raise AssertionError('Setup must not run')
    run_verified_delivery(q, tmp_path/'receipts', delta_inputs=inputs,
                          full_producer=full, full_verifier=lambda c,a: True)
    assert not full_calls


def test_invalid_capability_signature_rejected_before_queue(tmp_path):
    inputs = ctx.__wrapped__(tmp_path)
    q = _queue(tmp_path)
    evidence = _evidence(inputs)
    evidence['signature'] = b'\x00' * 64
    with pytest.raises(ValueError):
        enqueue_verified_delivery(q, 'delta', app_id=inputs['app_id'],
            base_version=inputs['base_version'], target_version=inputs['target_version'],
            verification=evidence)
    assert q.list() == []


def test_missing_evidence_rejected_before_queue(tmp_path):
    q = _queue(tmp_path)
    with pytest.raises(ValueError):
        enqueue_verified_delivery(q, 'auto', app_id='tr.example',
             base_version='1.0.0', target_version='1.0.1', verification={})
    assert q.list() == []


def test_patch_exe_without_trusted_producer_never_falls_back(tmp_path):
    inputs = ctx.__wrapped__(tmp_path)
    q = _queue(tmp_path)
    with pytest.raises(ValueError, match='Yalnızca Yama EXE'):
        _submit(q, inputs, 'patch_exe')
    assert q.list() == []


def test_full_plus_patch_requires_both_verified_backends(tmp_path):
    inputs = ctx.__wrapped__(tmp_path)
    q = _queue(tmp_path)
    jid, record = _submit(q, inputs, 'full_patch')
    assert record['effective'] == 'FULL_PLUS_PATCH'
    with pytest.raises(ValueError):
        run_verified_delivery(q, tmp_path/'receipts', delta_inputs=inputs)
    assert q.list()[0]['status'] == 'failed'


def test_modified_output_excluded_from_release_center(tmp_path):
    inputs = ctx.__wrapped__(tmp_path)
    q = _queue(tmp_path)
    jid, record = _submit(q, inputs, 'delta')
    run_verified_delivery(q, tmp_path/'receipts', delta_inputs=inputs)
    from contract_workflow_executor import verified_delta_adapters
    _, verify = verified_delta_adapters(inputs)
    assert len(release_center_verified_candidates(q, tmp_path/'receipts', delta_verifier=verify)) == 1
    from contract_queue_bridge import verified_publishing_handoff
    handoff = verified_publishing_handoff(q, tmp_path/'receipts', jid, verifiers={'delta':verify})
    handoff['assets']['delta-zip'].write_bytes(b'modified')
    assert release_center_verified_candidates(q, tmp_path/'receipts', delta_verifier=verify) == []


def test_no_unauthorized_publication_calls_or_files(tmp_path):
    inputs = ctx.__wrapped__(tmp_path)
    q = _queue(tmp_path)
    _submit(q, inputs, 'delta')
    assert all(row['operation'] == OPERATION for row in q.list())
    assert list(tmp_path.glob('*publish*')) == []
