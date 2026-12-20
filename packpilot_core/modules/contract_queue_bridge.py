"""Durable, non-publishing queue handoff for a frozen build contract.

The bridge intentionally does not select a build policy or give GitHub permission.
Its caller supplies *trusted* producer/verifier adapters for the frozen contract.
"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from build_contracts import BuildContract
from common_operation_queue import OperationQueue
from contract_job_runtime import ContractExecutionError, load_frozen_job
from contract_workflow_executor import (prepare_workflow, execute_workflow,
                                        recheck_workflow_result)
from verified_workflow_reuse import execute_or_reuse
from secure_update import no_links
from verified_source_snapshot import source_content_identity, UnsafeSource
from verified_github_checkout import verified_checkout_identity

OPERATION = 'packpilot-contract-execution-v1'
STAGE = 'contract-execute'
HANDOFF_SCHEMA = 'packpilot-contract-queue-handoff-v1'


def enqueue_contract(queue: OperationQueue, contract: BuildContract, *, source=None, receipt_directory=None, verified_local_source_root=None, verified_git_checkout_root=None, trusted_git_commit=None):
    """Persist exact frozen decision with job id; setting changes cannot affect it."""
    plan = prepare_workflow(contract)
    evidence = None
    git_evidence = None
    if verified_git_checkout_root is not None:
        if verified_local_source_root is not None or source is None or source.get('kind') != 'github':
            raise ContractExecutionError('Git kanıtı yalnız GitHub checkout kaynağı için kullanılabilir')
        if not isinstance(trusted_git_commit, str):
            raise ContractExecutionError('Bağımsız doğrulanmış sabit commit gerekli')
        git_root = Path(verified_git_checkout_root).absolute()
        git_evidence = {'path': str(git_root), 'commit': trusted_git_commit,
                        'sha256': verified_checkout_identity(git_root, expected_commit=trusted_git_commit)}
    elif trusted_git_commit is not None:
        raise ContractExecutionError('Git commit kanıtı olmadan kullanılamaz')
    if verified_local_source_root is not None:
        root = Path(verified_local_source_root).absolute()
        evidence = {'path': str(root), 'sha256': source_content_identity(root)}
        if source is not None:
            if source.get('kind') != 'computer':
                raise ContractExecutionError('GitHub kaynakları yerel kaynak kanıtıyla eşlenemez')
            if not isinstance(source.get('location'), str) or Path(source['location']).absolute() != root:
                raise ContractExecutionError('Seçili kaynak yolu doğrulanan yerel kaynakla uyuşmuyor')
    return queue.submit(contract.app_id, OPERATION, (STAGE,), source=source,
                        contract_job=plan.frozen_job, receipt_directory=receipt_directory,
                        verified_local_source=evidence, verified_git_checkout=git_evidence)


def _write_atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix='.contract-', suffix='.tmp', delete=False) as f:
            name = f.name
            json.dump(value, f, ensure_ascii=False, sort_keys=True, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if name and os.path.exists(name):
            os.unlink(name)


def _handoff_path(receipt_directory, job_id):
    from uuid import UUID
    if not isinstance(job_id, str) or len(job_id) != 32 or UUID(hex=job_id).hex != job_id:
        raise ContractExecutionError('Kuyruk iş kimliği geçersiz')
    root = no_links(Path(receipt_directory))
    return root / ('contract-' + job_id + '.json')


def execute_queued_contract(queue, receipt_directory, *, producers, verifiers, on_stage=None,
                            allow_verified_reuse=False, verified_source_sha256=None):
    """Consume the next queue job *only* if it is the registered contract operation.

    Keeps non-contract operations untouched; never dispatches unknown operations.
    In-progress jobs are recovered as interrupted by the normal queue restart
    procedure and are never blindly re-run.
    """
    if type(allow_verified_reuse) is not bool:
        raise ContractExecutionError("Yeniden kullanım seçimi geçersiz")
    if allow_verified_reuse and verified_source_sha256 is not None:
        import re
        if not isinstance(verified_source_sha256, str) or not re.fullmatch(r'[0-9a-f]{64}', verified_source_sha256):
            raise ContractExecutionError('Bağımsız doğrulanmış kaynak SHA-256 gerekli')
    if allow_verified_reuse and verified_source_sha256 is None:
        head = next((j for j in queue.list() if j['status'] == 'queued'), None)
        if head is None or head['operation'] != OPERATION:
            raise ContractExecutionError('Bağımsız doğrulanmış kaynak SHA-256 gerekli')
        local = head.get('verified_local_source')
        git = head.get('verified_git_checkout')
        if isinstance(local, dict):
            if source_content_identity(local['path']) != local['sha256']:
                raise ContractExecutionError('Kuyruğa alınmış kaynak değişti')
        elif isinstance(git, dict):
            if verified_checkout_identity(git['path'], expected_commit=git['commit']) != git['sha256']:
                raise ContractExecutionError('Git checkout değişti')
        else:
            raise ContractExecutionError('Bağımsız doğrulanmış kaynak SHA-256 gerekli')
    started = queue.start_next_if(OPERATION)
    if started is None:
        return None
    job_id = started['id']
    def job_stage(event):
        # Scope producer and queue events to the exact durable queue job.
        # The observer does not get to authorize production or publication.
        if on_stage is not None and isinstance(event, dict):
            on_stage({**event, 'job_id': job_id})
    try:
        if on_stage is not None:
            try:
                job_stage({'stage': 'queue-started', 'family': None, 'result': 'running'})
            except Exception:
                pass
        if started['operation'] != OPERATION or started['stages'] != [STAGE] or started['current'] != STAGE:
            raise ContractExecutionError('Beklenen sözleşme kuyruğu işi değil')
        recorded_dir = started.get('receipt_directory')
        if recorded_dir is not None and no_links(Path(recorded_dir)).resolve() != no_links(Path(receipt_directory)).resolve():
            raise ContractExecutionError('İş kayıtlı makbuz klasöründen farklı konumda çalıştırılamaz')
        local_source = started.get('verified_local_source')
        git_source = started.get('verified_git_checkout')
        if local_source is not None and git_source is not None:
            raise ContractExecutionError('Çelişen kaynak kanıtları')
        if allow_verified_reuse and local_source is not None:
            actual = source_content_identity(local_source['path'])
            if actual != local_source['sha256']:
                raise ContractExecutionError('Kuyruk kaydından sonra yerel kaynak içeriği değiştirildi')
            if verified_source_sha256 is not None and verified_source_sha256 != actual:
                raise ContractExecutionError('Verilen kaynak SHA-256 yerel kanıtla uyuşmuyor')
            source_digest = actual
        elif allow_verified_reuse and git_source is not None:
            actual = verified_checkout_identity(git_source['path'], expected_commit=git_source['commit'])
            if actual != git_source['sha256']:
                raise ContractExecutionError('Kuyruğa alınmış Git checkout değişti')
            if verified_source_sha256 is not None and verified_source_sha256 != actual:
                raise ContractExecutionError('Verilen kaynak SHA-256 Git kanıtıyla uyuşmuyor')
            source_digest = actual
        else:
            source_digest = verified_source_sha256
        if allow_verified_reuse and source_digest is None:
            raise ContractExecutionError('Bağımsız doğrulanmış kaynak SHA-256 gerekli')
        frozen = started.get('contract_job')
        verified = load_frozen_job(frozen)
        if verified.contract.app_id != started['app']:
            raise ContractExecutionError('Kuyruk uygulama kimliği sözleşmeyle uyuşmuyor')
        from contract_workflow_executor import ContractWorkflowPlan, STAGES
        plan = ContractWorkflowPlan(frozen, STAGES)
        if allow_verified_reuse:
            # Cache is scoped to exact frozen contract AND independently verified
            # source identity.  It never replaces the per-job queue handoff.
            cache_root = no_links(Path(receipt_directory))
            cache_path = cache_root / ('verified-output-' + verified.digest + '-' + source_digest + '.json')
            result, artifacts, _reused = execute_or_reuse(
                plan, producers=producers, verifiers=verifiers,
                receipt_path=cache_path, source_sha256=source_digest,
                allow_reuse=True, on_stage=job_stage)
        else:
            result, artifacts = execute_workflow(plan, producers=producers, verifiers=verifiers,
                                                 on_stage=job_stage)
        if allow_verified_reuse and local_source is not None:
            if source_content_identity(local_source['path']) != local_source['sha256']:
                raise ContractExecutionError('Üretim sırasında kaynak değişti; sonuç kabul edilmedi')
        if allow_verified_reuse and git_source is not None:
            if verified_checkout_identity(git_source['path'], expected_commit=git_source['commit']) != git_source['sha256']:
                raise ContractExecutionError('Üretim sırasında Git checkout değişti')
        recheck_workflow_result(result, artifacts)
        paths = {role: str(no_links(Path(path)).absolute()) for role, path in artifacts.items()}
        receipt = {'schema': HANDOFF_SCHEMA, 'queue_job_id': job_id,
                   'frozen_job': frozen, 'workflow_result': result,
                   'artifacts': paths, 'publishable': False}
        target = _handoff_path(receipt_directory, job_id)
        if target.exists():
            raise ContractExecutionError('Aynı iş için mevcut devir dosyası var')
        _write_atomic(target, receipt)
        queue.advance(job_id, STAGE, True)
        # A durable, completed queue handoff is the last observable success.
        # UI callback errors must never retroactively corrupt the queued job.
        if on_stage is not None:
            try:
                job_stage({'stage': 'queue-committed', 'family': None, 'result': 'success'})
            except Exception:
                pass
    except Exception as exc:
        # A failed queue handoff is a real worker failure, not a completion.
        # Never allow a presentation callback to mask the original exception.
        if on_stage is not None:
            try:
                job_stage({'stage': 'queue-failed', 'family': None, 'result': 'failed'})
            except Exception:
                pass
        queue.advance(job_id, STAGE, False, f'{type(exc).__name__}: {exc}')
        raise
    return job_id


def verified_publishing_handoff(queue, receipt_directory, job_id, *, verifiers):
    """Read-only, fail-closed publishing-center candidate; NEVER authorizes publish.

    Re-check current file hashes, frozen job, producer receipt and *independent*
    cryptographic verifier for each required family. Nothing is uploaded here.
    """
    job = next((x for x in queue.list() if x['id'] == job_id), None)
    if not job or job['operation'] != OPERATION or job['status'] != 'completed':
        raise ContractExecutionError('Tamamlanmış sözleşmeli kuyruk işi gerekli')
    path = _handoff_path(receipt_directory, job_id)
    if not path.is_file() or path.is_symlink():
        raise ContractExecutionError('Doğrulanabilir devir makbuzu bulunamadı')
    receipt = json.loads(path.read_text(encoding='utf-8'))
    if (not isinstance(receipt, dict) or set(receipt) !=
        {'schema','queue_job_id','frozen_job','workflow_result','artifacts','publishable'}
        or receipt['schema'] != HANDOFF_SCHEMA or receipt['queue_job_id'] != job_id
        or receipt['publishable'] is not False
        or receipt['frozen_job'] != job.get('contract_job')):
        raise ContractExecutionError('Devir makbuzu kuyruk sözleşmesine uymuyor')
    frozen = load_frozen_job(job['contract_job'])
    if frozen.contract.app_id != job['app']:
        raise ContractExecutionError('Uygulama kimliği değiştirildi')
    paths = receipt['artifacts']
    if not isinstance(paths, dict) or set(paths) != set(frozen.contract.required_assets):
        raise ContractExecutionError('Devir dosyaları eksik veya fazla')
    artifacts = {}
    for role, value in paths.items():
        if not isinstance(value, str) or not Path(value).is_absolute():
            raise ContractExecutionError('Devir dosyası yolu geçersiz')
        artifacts[role] = no_links(Path(value))
    recheck_workflow_result(receipt['workflow_result'], artifacts)
    for family in frozen.contract.outputs:
        verifier = verifiers.get(family) if isinstance(verifiers, dict) else None
        if not callable(verifier):
            raise ContractExecutionError(f'{family} için yayın doğrulayıcısı yok')
        from build_contracts import DELIVERABLES
        assets = {role: artifacts[role] for role in DELIVERABLES[family]}
        if verifier(frozen.contract, assets) is not True:
            raise ContractExecutionError(f'{family} imza doğrulaması başarısız')
    return {'job_id': job_id, 'contract': frozen.contract.record(),
            'assets': dict(artifacts), 'publishable': False}
