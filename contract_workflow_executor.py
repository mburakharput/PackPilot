"""Fail-closed local executor for frozen PackPilot build contracts.

The executor drives *existing* verified producers via injected adapters. It does
not grant publication authority, manufacture signatures, or enable an untested
Windows patch installer. Every requested output family must have its own
producer and cryptographic verifier before any output is accepted.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

from build_contracts import DELIVERABLES
from contract_job_runtime import (ContractExecutionError, freeze_job,
                                  load_frozen_job, finish_job,
                                  recheck_finished_job)


@dataclass(frozen=True)
class ContractStage:
    name: str
    family: str | None = None


@dataclass(frozen=True)
class ContractWorkflowPlan:
    frozen_job: dict
    stages: tuple[ContractStage, ...]


STAGES = (
    ContractStage('contract-check'),
    ContractStage('produce'),
    ContractStage('cryptographic-verification'),
    ContractStage('output-receipt'),
    ContractStage('local-handoff'),
)


def prepare_workflow(contract):
    """Freeze the resolved effective contract before the first side effect."""
    job = freeze_job(contract)
    return ContractWorkflowPlan(job.record(), STAGES)


def _adapters(adapters, families, *, kind):
    if not isinstance(adapters, Mapping):
        raise ContractExecutionError(f'{kind} eşlemesi eksik')
    for family in families:
        if not callable(adapters.get(family)):
            raise ContractExecutionError(f'{family} için güvenilir {kind} bağlanmadı')


def execute_workflow(plan, *, producers, verifiers, on_stage=None):
    """Run the exact effective contract with no silent policy fallback.

    Producers accept the immutable contract and return a mapping of exact
    artifact roles -> on-disk paths, e.g. delta-zip/delta-manifest/delta-signature.
    Verifiers independently verify signatures, release identity, version,
    updater compatibility and hashes, and must return literal True.

    No publish call is made. The returned receipt is always publishable=False.
    The caller must securely store/recheck the receipt, and seek separate
    explicit user approval before a remote publication step.
    """
    if not isinstance(plan, ContractWorkflowPlan) or plan.stages != STAGES:
        raise ContractExecutionError('İş akışı planı geçersiz')
    job = load_frozen_job(plan.frozen_job)
    families = job.contract.outputs
    # Fail before making artifacts when any family is missing. Patch EXE is
    # intentionally unavailable until a trusted Windows adapter is installed.
    _adapters(producers, families, kind='üretici')
    _adapters(verifiers, families, kind='imza doğrulayıcısı')
    if on_stage is not None and not callable(on_stage):
        raise ContractExecutionError('Aşama bildirimi geçersiz')

    history = []
    def stage(name, family=None, result='success'):
        entry = {'stage': name, 'family': family, 'result': result}
        history.append(entry)
        if on_stage is not None:
            on_stage(dict(entry))

    stage('contract-check')
    artifacts = {}
    for family in families:
        expected = set(DELIVERABLES[family])
        try:
            # Transient lifecycle events are deliberately excluded from the
            # signed/validated result history; they are display-only.
            if on_stage is not None:
                on_stage({'stage': 'producing', 'family': family, 'result': 'running'})
            produced = producers[family](job.contract)
            if not isinstance(produced, Mapping) or set(produced) != expected:
                raise ContractExecutionError(f'{family} çıktıları sözleşmeye uymuyor')
            # Resolve paths only after checking exact role set; avoid accepting
            # unknown files or synthesized signing receipts.
            values = {}
            for role in DELIVERABLES[family]:
                value = produced[role]
                if not isinstance(value, (str, Path)):
                    raise ContractExecutionError('Üretim dosyası yolu geçersiz')
                values[role] = Path(value)
            artifacts.update(values)
            stage('produce', family)
            if on_stage is not None:
                on_stage({'stage': 'verifying', 'family': family, 'result': 'running'})
            if verifiers[family](job.contract, dict(values)) is not True:
                raise ContractExecutionError(f'{family} kriptografik doğrulaması başarısız')
            stage('cryptographic-verification', family)
        except BaseException:
            stage('failed', family, 'failed')
            # Do not delete unknown producer-owned assets; no partial receipt.
            raise
    finished = finish_job(plan.frozen_job, artifacts)
    stage('output-receipt')
    recheck_finished_job(finished, artifacts)
    stage('local-handoff')
    return {'schema': 'packpilot-contract-workflow-v1',
            'frozen_job': plan.frozen_job,
            'finished': finished, 'stages': history,
            'publishable': False}, artifacts


def recheck_workflow_result(result, artifacts):
    """Recheck integrity at handoff; no trust implied by a stage log."""
    if (not isinstance(result, dict) or set(result) !=
            {'schema', 'frozen_job', 'finished', 'stages', 'publishable'} or
            result['schema'] != 'packpilot-contract-workflow-v1' or
            result['publishable'] is not False):
        raise ContractExecutionError('İş sonucu kayıt biçimi geçersiz')
    load_frozen_job(result['frozen_job'])
    if result['finished']['job'] != result['frozen_job']:
        raise ContractExecutionError('İş sonucu farklı sözleşmeye ait')
    job = load_frozen_job(result['frozen_job'])
    expected = [{'stage': 'contract-check', 'family': None, 'result': 'success'}]
    for family in job.contract.outputs:
        expected += [
            {'stage': 'produce', 'family': family, 'result': 'success'},
            {'stage': 'cryptographic-verification', 'family': family, 'result': 'success'},
        ]
    expected += [
        {'stage': 'output-receipt', 'family': None, 'result': 'success'},
        {'stage': 'local-handoff', 'family': None, 'result': 'success'},
    ]
    if result['stages'] != expected:
        raise ContractExecutionError('İş aşama kaydı geçersiz')
    recheck_finished_job(result['finished'], artifacts)
    return result


def verified_delta_adapters(delta_inputs):
    """Real Ed25519-backed producer/verifier for signed third-party delta.

    Caller must first resolve the frozen contract from *verified* release and
    layout evidence; this factory does not claim a capability from UI inputs.
    """
    from delivery_delta_builder import (build_signed_delivery_delta,
                                        verify_signed_delivery_delta)
    from delivery_evidence import trusted_capability
    if not isinstance(delta_inputs, dict):
        raise ContractExecutionError('Doğrulanmış delta üretim girdileri gerekli')
    required = {'app_id', 'base_version', 'target_version', 'old_root', 'new_root',
                'installed_updater', 'capability_raw', 'capability_signature',
                'pinned_public_key', 'signing_private_key', 'output_dir'}
    if set(delta_inputs) != required:
        raise ContractExecutionError('İmzalı delta girdileri eksik veya fazladan')

    def produce(contract):
        if ('delta' not in contract.outputs or contract.app_id != delta_inputs['app_id']
                or contract.base_version != delta_inputs['base_version']
                or contract.target_version != delta_inputs['target_version']):
            raise ContractExecutionError('Delta üretim girdileri iş sözleşmesiyle uyuşmuyor')
        archive, manifest, signature = build_signed_delivery_delta(**delta_inputs)
        return dict(zip(DELIVERABLES['delta'], (archive, manifest, signature)))

    def verify(contract, assets):
        data = [assets[role].read_bytes() for role in DELIVERABLES['delta']]
        doc = verify_signed_delivery_delta(*data, delta_inputs['pinned_public_key'],
                                           app_id=contract.app_id,
                                           base_version=contract.base_version,
                                           target_version=contract.target_version,
                                           installed_updater=delta_inputs['installed_updater'])
        cap = trusted_capability(
            delta_inputs['capability_raw'], delta_inputs['capability_signature'],
            delta_inputs['pinned_public_key'], app_id=contract.app_id,
            base_version=contract.base_version,
            target_version=contract.target_version)
        import hashlib
        if (doc['capability_sha256'] != hashlib.sha256(delta_inputs['capability_raw']).hexdigest()
                or doc['updater_sha256'] != cap['updater_sha256']):
            raise ContractExecutionError('Delta yeteneği ve imzalı manifest eşleşmiyor')
        return True

    return produce, verify


def verified_patch_exe_adapters(patch_inputs):
    """Detached signed patch-EXE build/verify adapters for the contract executor.

    This is deliberately not an eligibility grant: a PATCH_EXE_ONLY job must
    already have an independently verified capability and frozen contract.
    The generated EXE is verification-only until Windows installation tests.
    """
    from delivery_patch_exe_builder import build_signed_patch_exe, verify_signed_patch_exe
    if not isinstance(patch_inputs, dict):
        raise ContractExecutionError('Yama EXE üretim girdileri gerekli')
    required = {'delta_zip', 'delta_manifest', 'delta_signature', 'capability_raw',
                'capability_signature', 'pinned_public_key', 'signing_private_key',
                'installed_updater', 'app_id', 'base_version', 'target_version',
                'output_dir', 'publisher_thumbprint'}
    if set(patch_inputs) != required:
        raise ContractExecutionError('Yama EXE üretim girdileri eksik veya fazla')

    def produce(contract):
        if ('patch_exe' not in contract.outputs or
                contract.app_id != patch_inputs['app_id'] or
                contract.base_version != patch_inputs['base_version'] or
                contract.target_version != patch_inputs['target_version']):
            raise ContractExecutionError('Yama EXE girdileri iş sözleşmesiyle uyuşmuyor')
        created = build_signed_patch_exe(**patch_inputs)
        return dict(zip(DELIVERABLES['patch_exe'], created))

    def verify(contract, assets):
        if set(assets) != set(DELIVERABLES['patch_exe']):
            raise ContractExecutionError('Yama EXE dosyaları eksik')
        verify_signed_patch_exe(
            patch_exe=assets['patch-exe'], patch_manifest=assets['patch-manifest'],
            patch_signature=assets['patch-signature'],
            pinned_public_key=patch_inputs['pinned_public_key'],
            publisher_thumbprint=patch_inputs['publisher_thumbprint'],
            app_id=contract.app_id, base_version=contract.base_version,
            target_version=contract.target_version,
        )
        return True

    return produce, verify
