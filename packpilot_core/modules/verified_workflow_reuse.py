"""Optional, fail-closed reuse for local contract workflow output receipts.

Never reuse a display journal. Reuse requires frozen job equality, output hashes,
revalidation by each trusted cryptographic verifier, and explicit caller opt-in. The source_sha256 MUST originate from independently
verified local tree content or a trusted pinned GitHub source record.
This layer does not reuse signatures, installations, approvals or remote publishing.
"""
import json
import os
import re
import tempfile
from pathlib import Path

from build_contracts import DELIVERABLES
from contract_job_runtime import ContractExecutionError, load_frozen_job
from contract_workflow_executor import execute_workflow, recheck_workflow_result, _adapters
from secure_update import no_links

SCHEMA = 'packpilot-local-verified-workflow-reuse-v1'


def _validate_path(path):
    path = Path(path)
    # Check the whole ancestor chain, including Windows junctions.
    try:
        return no_links(path)
    except ValueError as exc:
        raise ContractExecutionError('Makbuz bağlantı yolu reddedildi') from exc


def _load(path, plan, verifiers, source_sha256):
    if not path.is_file() or path.stat().st_size > 262144:
        raise ContractExecutionError('Makbuz mevcut değil veya aşırı büyük')
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or set(data) != {'schema', 'result', 'outputs', 'source_sha256'} or data['schema'] != SCHEMA:
        raise ContractExecutionError('Kalıcı makbuz şeması geçersiz')
    result, saved = data['result'], data['outputs']
    if data['source_sha256'] != source_sha256:
        raise ContractExecutionError('Makbuz doğrulanmış kaynak kimliği farklı')
    if not isinstance(result, dict) or result.get('frozen_job') != plan.frozen_job:
        raise ContractExecutionError('Makbuz kaynak/sürüm/sözleşme kimliği farklı')
    job = load_frozen_job(plan.frozen_job)
    if not isinstance(saved, dict) or set(saved) != set(job.contract.required_assets):
        raise ContractExecutionError('Makbuz çıktı rolleri farklı')
    outputs = {}
    for role, value in saved.items():
        if not isinstance(value, str) or not Path(value).is_absolute():
            raise ContractExecutionError('Makbuz çıktı yolu geçersiz')
        outputs[role] = no_links(Path(value))
    recheck_workflow_result(result, outputs)
    for family in job.contract.outputs:
        assets = {role: outputs[role] for role in DELIVERABLES[family]}
        if verifiers[family](job.contract, assets) is not True:
            raise ContractExecutionError('Tekrar kullanım imza doğrulaması başarısız')
    # Race-resistance: files may have changed during signature verification.
    recheck_workflow_result(result, outputs)
    return result, outputs


def _store(path, result, outputs, source_sha256):
    path = _validate_path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.is_symlink():
        raise ContractExecutionError('Makbuz bağlantı dosyası reddedildi')
    from path_safety import resolve_existing
    payload = {'schema': SCHEMA, 'source_sha256': source_sha256, 'result': result,
               'outputs': {role: str(resolve_existing(p)) for role, p in outputs.items()}}
    raw = json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    if len(raw) > 262144:
        raise ContractExecutionError('Makbuz boyutu sınırı aşıldı')
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='wb', prefix='.receipt-', suffix='.tmp',
                                         dir=path.parent, delete=False) as fp:
            temporary = Path(fp.name)
            fp.write(raw)
            fp.flush()
            os.fsync(fp.fileno())
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def execute_or_reuse(plan, *, producers, verifiers, receipt_path, source_sha256, allow_reuse=False, on_stage=None):
    """Return (result, outputs, reused); fail closed on invalid cached evidence.

    When reuse is requested but evidence is absent/invalid, run producers again.
    Never silently reuse solely because a journal row says 'Tamamlandı'.
    """
    if not isinstance(source_sha256, str) or not re.fullmatch(r'[a-f0-9]{64}', source_sha256):
        raise ContractExecutionError('İçerik doğrulamalı kaynak SHA-256 kimliği gerekli')
    job = load_frozen_job(plan.frozen_job)
    _adapters(verifiers, job.contract.outputs, kind='imza doğrulayıcısı')
    path = _validate_path(receipt_path)
    if allow_reuse:
        try:
            result, outputs = _load(path, plan, verifiers, source_sha256)
        except (ContractExecutionError, OSError, ValueError, TypeError, KeyError, json.JSONDecodeError):
            pass  # Failed verification means full re-execution, not an unsafe skip.
        else:
            if on_stage:
                on_stage({'stage': 'verified-reuse', 'family': None, 'result': 'success'})
            return result, outputs, True
    result, outputs = execute_workflow(plan, producers=producers, verifiers=verifiers,
                                       on_stage=on_stage)
    _store(path, result, outputs, source_sha256)
    return result, outputs, False
