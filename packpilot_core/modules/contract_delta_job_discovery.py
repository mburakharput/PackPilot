"""Read-only suggestions for completed DELTA_ONLY queue handoffs.

Discovery is not a trust assertion: the independent signing/capability verifier
in contract_delta_draft_cli MUST revalidate everything before GitHub writes.
"""
from __future__ import annotations

import json
from pathlib import Path

from common_operation_queue import OperationQueue
from contract_queue_bridge import OPERATION, HANDOFF_SCHEMA, _handoff_path
from contract_job_runtime import load_frozen_job
from contract_workflow_executor import recheck_workflow_result
from secure_update import no_links


def discover_delta_draft_jobs(queue_file, receipt_dir=None, *, app_id):
    """List only hash-consistent completed jobs for one exact app.

    Never guesses receipt directories, silently selects an ambiguous job,
    trusts a queued application's label, or makes a GitHub API call.
    """
    if not isinstance(app_id, str) or not app_id:
        raise ValueError('Uygulama kimliği zorunlu')
    queue_path = no_links(Path(queue_file))
    receipt_root = no_links(Path(receipt_dir)) if receipt_dir else None
    if not queue_path.is_file() or (receipt_root is not None and not receipt_root.is_dir()):
        return []
    candidates = []
    for job in OperationQueue(queue_path).list():
        if (job.get('app') != app_id or job.get('operation') != OPERATION
                or job.get('status') != 'completed'):
            continue
        try:
            frozen = load_frozen_job(job['contract_job'])
            contract = frozen.contract
            if contract.app_id != app_id or contract.effective != 'DELTA_ONLY':
                continue
            recorded = job.get('receipt_directory')
            if recorded is not None:
                if not isinstance(recorded, str) or not Path(recorded).is_absolute():
                    continue
                recorded_root = no_links(Path(recorded))
                if receipt_root is not None and recorded_root.resolve() != receipt_root.resolve():
                    continue
                candidate_root = recorded_root
            else:
                # Legacy jobs have no recorded path and require explicit selection.
                candidate_root = receipt_root
            if candidate_root is None or not candidate_root.is_dir():
                continue
            receipt_path = _handoff_path(candidate_root, job['id'])
            if not receipt_path.is_file() or receipt_path.is_symlink() or receipt_path.stat().st_size > 1024 * 1024:
                continue
            receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
            if (not isinstance(receipt, dict) or set(receipt) !=
                {'schema', 'queue_job_id', 'frozen_job', 'workflow_result', 'artifacts', 'publishable'}
                    or receipt['schema'] != HANDOFF_SCHEMA
                    or receipt['queue_job_id'] != job['id']
                    or receipt['frozen_job'] != job['contract_job']
                    or receipt['publishable'] is not False):
                continue
            assets = receipt['artifacts']
            if not isinstance(assets, dict) or set(assets) != set(contract.required_assets):
                continue
            paths = {}
            for role, path in assets.items():
                if not isinstance(path, str) or not Path(path).is_absolute():
                    raise ValueError('Geçersiz devir dosyası yolu')
                paths[role] = no_links(Path(path))
            recheck_workflow_result(receipt['workflow_result'], paths)
            candidates.append({'job_id': job['id'], 'app': app_id,
                               'base_version': contract.base_version,
                               'target_version': contract.target_version,
                               'updated_at': job.get('updated_at', ''),
                               'receipt_dir': str(candidate_root)})
        except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError):
            continue
    return sorted(candidates, key=lambda item: (item['updated_at'], item['job_id']), reverse=True)
