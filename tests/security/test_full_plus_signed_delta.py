"""Composite pipeline with real Ed25519 proofs (Windows install not simulated)."""
import hashlib
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from tests.security.test_signed_delivery_delta import ctx
from common_operation_queue import OperationQueue
from contract_execution_router import enqueue_verified_delivery, run_verified_delivery
from contract_queue_bridge import verified_publishing_handoff
from contract_workflow_executor import verified_delta_adapters
from verified_full_setup_adapter import verify_full_setup_assets
from contract_job_runtime import ContractExecutionError


def fixture(tmp_path):
    delta = ctx.__wrapped__(tmp_path)
    private = serialization.load_pem_private_key(delta['signing_private_key'].read_bytes(), None)
    out = tmp_path/'signed-setup'
    out.mkdir()
    app = 'org.demo.app'
    version = delta['target_version']
    exe = out/'demo-setup.exe'
    manifest = out/'demo-setup.json'
    signature = out/'demo-setup.json.sig'

    def producer(contract):
        assert contract.app_id == app and contract.target_version == version
        exe.write_bytes(b'MZ'+b'full setup artifact' * 8)
        doc = {'schema':1, 'app':app, 'version':version, 'tag':f'{app}-v{version}',
               'name':exe.name, 'size':exe.stat().st_size,
               'sha256':hashlib.sha256(exe.read_bytes()).hexdigest()}
        raw = json.dumps(doc,sort_keys=True).encode()
        manifest.write_bytes(raw)
        signature.write_text(private.sign(raw).hex())
        return {'setup-exe':exe,'setup-manifest':manifest,'setup-signature':signature}
    return delta, (exe,manifest,signature), producer


def enqueue(tmp_path, delta, mode='full_patch'):
    queue = OperationQueue(tmp_path/'jobs.json')
    evidence = {'raw':delta['capability_raw'], 'signature':delta['capability_signature'],
                'public_key':delta['pinned_public_key'], 'old_root':delta['old_root'],
                'new_root':delta['new_root'], 'installed_updater':delta['installed_updater'],
                'full_available':True}
    jid, contract = enqueue_verified_delivery(queue,mode,app_id=delta['app_id'],
               base_version=delta['base_version'],target_version=delta['target_version'],
               verification=evidence)
    return queue,jid,contract


def test_full_plus_real_signed_delta_complete_receipt(tmp_path):
    delta, paths, producer = fixture(tmp_path)
    queue,jid,contract = enqueue(tmp_path,delta)
    assert contract['effective']=='FULL_PLUS_PATCH'
    signed_full = {'producer':producer, 'pinned_public_key':delta['pinned_public_key'],
                   'manifest_app':delta['app_id']}
    receipt_dir=tmp_path/'receipts'
    assert run_verified_delivery(queue,receipt_dir,delta_inputs=delta,signed_full_setup=signed_full)==jid
    assert queue.list()[0]['status']=='completed'
    _, delta_verify=verified_delta_adapters(delta)
    from verified_full_setup_adapter import verified_full_setup_adapters
    _, full_verify=verified_full_setup_adapters(**signed_full)
    handoff=verified_publishing_handoff(queue,receipt_dir,jid,
                        verifiers={'full':full_verify,'delta':delta_verify})
    assert set(handoff['assets'])=={'setup-exe','setup-manifest','setup-signature',
                                    'delta-zip','delta-manifest','delta-signature'}
    assert handoff['publishable'] is False
    paths[0].write_bytes(b'MZtampered')
    with pytest.raises((ContractExecutionError,ValueError)):
        verified_publishing_handoff(queue,receipt_dir,jid,
                        verifiers={'full':full_verify,'delta':delta_verify})


def test_full_only_no_delta_producer_invoked(tmp_path):
    delta, paths, producer=fixture(tmp_path)
    queue,jid,contract=enqueue(tmp_path,delta,'full')
    assert contract['effective']=='FULL_SETUP'
    run_verified_delivery(queue,tmp_path/'receipts',signed_full_setup={
        'producer':producer, 'pinned_public_key':delta['pinned_public_key'],
        'manifest_app':delta['app_id']})
    assert queue.list()[0]['status']=='completed'
    assert not list((tmp_path/'receipts').glob('*delta*'))


def test_signed_setup_wrong_identity_rejected(tmp_path):
    delta,paths,producer=fixture(tmp_path)
    queue,jid,contract=enqueue(tmp_path,delta,'full')
    inputs={'producer':producer,'pinned_public_key':delta['pinned_public_key'],
            'manifest_app':'other.app'}
    with pytest.raises(ContractExecutionError,match='kimliği'):
        run_verified_delivery(queue,tmp_path/'receipts',signed_full_setup=inputs)
    assert queue.list()[0]['status']=='failed'


def test_signed_setup_bad_signature_fails(tmp_path):
    delta,paths,producer=fixture(tmp_path)
    queue,jid,contract=enqueue(tmp_path,delta,'full')
    def tampered(c):
        result=producer(c)
        paths[2].write_text('00'*64)
        return result
    with pytest.raises(ContractExecutionError,match='imzası'):
        run_verified_delivery(queue,tmp_path/'receipts',signed_full_setup={
            'producer':tampered, 'pinned_public_key':delta['pinned_public_key'],
            'manifest_app':delta['app_id']})
    assert queue.list()[0]['status']=='failed'


def test_missing_full_producer_blocks_before_delta(tmp_path):
    delta,paths,producer=fixture(tmp_path)
    queue,jid,contract=enqueue(tmp_path,delta)
    with pytest.raises(ContractExecutionError,match='full'):
        run_verified_delivery(queue,tmp_path/'receipts',delta_inputs=delta)
    assert not (tmp_path/'receipts').exists()


def test_duplicate_full_binding_fails_closed(tmp_path):
    delta,paths,producer=fixture(tmp_path)
    queue,jid,contract=enqueue(tmp_path,delta,'full')
    with pytest.raises(ValueError,match='iki doğrulama'):
        run_verified_delivery(queue,tmp_path/'receipts',
            signed_full_setup={'producer':producer,'pinned_public_key':delta['pinned_public_key'],
                               'manifest_app':delta['app_id']},
            full_producer=producer,full_verifier=lambda c,a:True)
    assert queue.list()[0]['status']=='queued'
