"""Shared fail-closed UI entry point for the r351 contract queue.

No GUI controls, paths from settings, or claimed capabilities are trusted here.
The verified release-layout evidence is rechecked before enqueue; the queued
contract is immutable and never authorizes GitHub publication.
"""
from __future__ import annotations

from common_operation_queue import OperationQueue
from contract_queue_bridge import enqueue_contract, execute_queued_contract
from contract_workflow_executor import verified_delta_adapters
from delivery_output_engine import resolve_verified_build_contract
from build_contracts import DELIVERABLES
from delivery_mode_policy import check_mode


class ContractRoutingError(ValueError):
    pass


def enqueue_verified_delivery(queue: OperationQueue, mode: str, *, app_id: str,
                              base_version: str, target_version: str,
                              verification: dict, source=None, receipt_directory=None) -> tuple[str, dict]:
    """Resolve exact selected policy from cryptographically verified evidence.

    Return the persisted job id and a *display-only* contract summary. The
    requested/effective pair stays frozen in queue. No producer runs here.
    """
    check_mode(mode)
    if not isinstance(queue, OperationQueue) or not isinstance(verification, dict):
        raise ContractRoutingError('İş kuyruğu veya doğrulama kanıtı eksik')
    required = {'raw', 'signature', 'public_key', 'old_root', 'new_root',
                'installed_updater', 'full_available'}
    if set(verification) != required or type(verification['full_available']) is not bool:
        raise ContractRoutingError('Sürüm ve güncelleyici doğrulama girdileri eksik')
    contract = resolve_verified_build_contract(
        mode, app_id=app_id, base_version=base_version,
        target_version=target_version, **verification)
    job_id = enqueue_contract(queue, contract, source=source, receipt_directory=receipt_directory)
    return job_id, contract.record()


def run_verified_delivery(queue: OperationQueue, receipts, *, delta_inputs=None,
                          full_producer=None, full_verifier=None, patch_inputs=None,
                          signed_full_setup=None, on_stage=None):
    """Execute next frozen contract using only independently verified adapters.

    Missing Windows patch-EXE producer fails closed. Never attempts GitHub draft
    creation, and never falls back from a mandatory patch to full Setup.
    """
    if not isinstance(queue, OperationQueue):
        raise ContractRoutingError('Geçerli bir sözleşmeli iş kuyruğu gerekli')
    producers, verifiers = {}, {}
    if delta_inputs is not None:
        producers['delta'], verifiers['delta'] = verified_delta_adapters(delta_inputs)
    if patch_inputs is not None:
        from contract_workflow_executor import verified_patch_exe_adapters
        producers['patch_exe'], verifiers['patch_exe'] = verified_patch_exe_adapters(patch_inputs)
    if signed_full_setup is not None:
        if full_producer is not None or full_verifier is not None:
            raise ContractRoutingError('Tam Setup için iki doğrulama yolu aynı anda kullanılamaz')
        if not isinstance(signed_full_setup, dict) or set(signed_full_setup) != {
                'producer', 'pinned_public_key', 'manifest_app'}:
            raise ContractRoutingError('İmzalı tam Setup üretim girdileri eksik')
        from verified_full_setup_adapter import verified_full_setup_adapters
        full_producer, full_verifier = verified_full_setup_adapters(**signed_full_setup)
    if (full_producer is None) != (full_verifier is None):
        raise ContractRoutingError('Tam Setup üretici ve doğrulayıcısı birlikte gerekli')
    if full_producer is not None:
        if not callable(full_producer) or not callable(full_verifier):
            raise ContractRoutingError('Tam Setup bağlayıcıları geçersiz')
        producers['full'] = full_producer
        verifiers['full'] = full_verifier
    return execute_queued_contract(queue, receipts, producers=producers, verifiers=verifiers,
                                   on_stage=on_stage)


def release_center_verified_candidates(queue: OperationQueue, receipts, *,
                                       delta_verifier=None, full_verifier=None,
                                       app_id=None):
    """Read-only publishing-center projection with independent re-verification.

    A verified candidate is NOT a GitHub draft or permission to publish.
    """
    if not isinstance(queue, OperationQueue):
        raise ContractRoutingError('Geçerli bir sözleşmeli iş kuyruğu gerekli')
    verifiers = {}
    if callable(delta_verifier):
        verifiers['delta'] = delta_verifier
    if callable(full_verifier):
        verifiers['full'] = full_verifier
    from release_center_jobs import list_contract_handoffs
    candidates = list_contract_handoffs(queue, receipts, verifiers=verifiers)
    if app_id is not None:
        candidates = [item for item in candidates if item['app'] == app_id]
    return candidates
