from pathlib import Path
import pytest
from tests.security.test_signed_delivery_delta import ctx
from contract_delivery_command import execute_signed_delta, DeliveryCommandError, main


def kwargs(tmp_path, inputs, mode='delta'):
    evidence_dir = tmp_path / 'evidence'
    evidence_dir.mkdir()
    capability = evidence_dir / 'capability.json'
    capability.write_bytes(inputs['capability_raw'])
    signature = evidence_dir / 'capability.sig'
    signature.write_bytes(inputs['capability_signature'])
    receipts = tmp_path / 'receipts'
    receipts.mkdir()
    return dict(mode=mode, app_id=inputs['app_id'],
                base_version=inputs['base_version'],
                target_version=inputs['target_version'],
                capability_path=capability, signature_path=signature,
                public_key=inputs['pinned_public_key'], old_root=inputs['old_root'],
                new_root=inputs['new_root'], installed_updater=inputs['installed_updater'],
                signing_private_key=inputs['signing_private_key'],
                output_dir=inputs['output_dir'], queue_file=tmp_path/'queue.json',
                receipt_dir=receipts)


def test_real_signed_delta_from_single_entry(tmp_path):
    inputs = ctx.__wrapped__(tmp_path)
    value = execute_signed_delta(**kwargs(tmp_path, inputs))
    assert value['requested'] == 'delta'
    assert value['effective'] == 'DELTA_ONLY'
    assert value['publishable'] is False
    assert set(value['assets']) == {'delta-zip','delta-manifest','delta-signature'}
    assert all(Path(p).is_file() for p in value['assets'].values())


def test_auto_real_delta_skips_full(tmp_path):
    inputs = ctx.__wrapped__(tmp_path)
    value = execute_signed_delta(**kwargs(tmp_path, inputs, 'auto'))
    assert value['effective'] == 'DELTA_ONLY'
    assert not list(Path(inputs['output_dir']).glob('*.exe'))


def test_invalid_signature_does_not_queue(tmp_path):
    inputs = ctx.__wrapped__(tmp_path)
    kw = kwargs(tmp_path, inputs)
    kw['signature_path'].write_bytes(b'\x00' * 64)
    with pytest.raises(ValueError):
        execute_signed_delta(**kw)
    assert not kw['queue_file'].exists()


def test_unavailable_exe_method_fail_closed(tmp_path):
    inputs = ctx.__wrapped__(tmp_path)
    kw = kwargs(tmp_path, inputs)
    kw['mode'] = 'patch_exe'
    with pytest.raises(DeliveryCommandError):
        execute_signed_delta(**kw)
    assert not kw['queue_file'].exists()


def test_missing_receipt_dir_rejected_before_enqueue(tmp_path):
    inputs = ctx.__wrapped__(tmp_path)
    kw = kwargs(tmp_path, inputs)
    kw['receipt_dir'].rmdir()
    with pytest.raises(DeliveryCommandError):
        execute_signed_delta(**kw)
    assert not kw['queue_file'].exists()


def test_previous_queued_job_blocks_new_submission(tmp_path):
    inputs = ctx.__wrapped__(tmp_path)
    kw = kwargs(tmp_path, inputs)
    from common_operation_queue import OperationQueue
    queue = OperationQueue(kw['queue_file'])
    queue.submit('other', 'build', ['build'])
    with pytest.raises(DeliveryCommandError):
        execute_signed_delta(**kw)
    assert len(queue.list()) == 1
