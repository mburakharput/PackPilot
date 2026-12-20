"""Shared read-only job review, bound to the durable owner and evidence ledger.

The result is an observation, never an execution or publication permit. The
actual operations continue to acquire their existing per-job leases and verify
all inputs again. Do not use a global UI progress file as a source of proof.
"""
from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager

from packpilot_core.managed_workflow import recovery_plan


@contextmanager
def reviewed_job_snapshot(job, *, app=None, version=None, trusted_key=None):
    from common_job_workspace import validate, state
    from packpilot_core.managed_lease import review_scope
    from job_lock import operation_status
    path, owner = validate(job, app=app, version=version)
    with review_scope(path) as stable:
        before = state(path)
        status = operation_status(path)
        if not stable and not status['marker_present']:
            raise ValueError('İş inceleme sırasında değişti; kanıtlar yeniden incelenmeli.')
        evidence = _review(path, app=app, version=version, trusted_key=trusted_key, allow_hash=stable)
        if validate(path)[1] != owner or state(path) != before or operation_status(path) != status:
            raise ValueError('İş inceleme sırasında değişti; kanıtlar yeniden incelenmeli.')
        yield evidence
        if validate(path)[1] != owner or state(path) != before or operation_status(path) != status:
            raise ValueError('İş inceleme sırasında değişti; kanıtlar yeniden incelenmeli.')


def review_managed_job(job, *, app=None, version=None, trusted_key=None):
    with reviewed_job_snapshot(job, app=app, version=version, trusted_key=trusted_key) as result:
        return result


def _review(job, *, app=None, version=None, trusted_key=None, allow_hash=False):
    from common_job_workspace import validate, state
    from managed_job_evidence import inspect_job
    from job_lock import operation_status

    path, owner = validate(job, app=app, version=version)
    before = state(path)
    status = operation_status(path)
    # A concurrent or interrupted mutation is not a stable basis for a review.
    # Do not hash a potentially half-written source/output tree in that case.
    if not allow_hash and not status['marker_present']:
        raise ValueError('İş inceleme sırasında değişti; kanıtlar yeniden incelenmeli.')
    if status['marker_present']:
        evidence = {
            'app': owner['app'], 'version': owner['version'], 'path': str(path),
            'recorded_steps': tuple(before['steps']), 'verified_steps': [],
            'issues': ['İşlem kilidi mevcut; yerel kanıtlar yeniden doğrulanmadı.'],
            'remote_verification_required': any(s in before['steps'] for s in ('draft', 'publish', 'remote_verify')),
        }
    else:
        evidence = inspect_job(path, app=owner['app'], trusted_key=trusted_key)
    _, after_owner = validate(path, app=owner['app'], version=owner['version'])
    after = state(path)
    after_status = operation_status(path)
    if (after_owner != owner or after != before or after_status != status):
        raise ValueError('İş inceleme sırasında değişti; kanıtlar yeniden incelenmeli.')
    if (evidence.get('app') != owner['app'] or evidence.get('version') != owner['version']
            or evidence.get('path') != str(path)
            or set(evidence.get('recorded_steps', ())) != set(before['steps'])):
        raise ValueError('İnceleme kanıtları seçilen işin kimliğiyle uyuşmuyor.')
    source = before['steps'].get('source', {})
    evidence['job_identity'] = {
        'id': owner['id'], 'app': owner['app'], 'version': owner['version'],
        'application_id': source.get('app_id', owner['app']),
        'technology': source.get('technology'), 'inputs_sha256': source.get('inputs_sha256'),
        'source_sha256': source.get('source_sha256'), 'source_commit': source.get('commit'),
        'ledger_sha256': hashlib.sha256(json.dumps(before, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode('utf-8')).hexdigest(),
    }
    evidence['operation_status'] = status
    evidence['recovery'] = recovery_plan(evidence, locked=status['marker_present'])
    evidence['execution_authorized'] = evidence['publication_authorized'] = False
    return evidence


def drop_stale_evidence(job, *, app=None, version=None, trusted_key=None):
    """Explicit resume step: discard only recorded local evidence that no longer verifies.

    Verified earlier stages (for example passing tests) are kept, so they are not
    repeated. Remote draft/publish records are never dropped here; the ledger's
    own guard raises and remote reconciliation must happen first.
    """
    from common_job_workspace import invalidate, validate
    from packpilot_core.managed_lease import operation_scope
    path, _ = validate(job, app=app, version=version)
    report = review_managed_job(path, app=app, version=version, trusted_key=trusted_key)
    if report['operation_status']['marker_present']:
        raise ValueError('İş kullanımda veya kesilmiş; önce işlem kilidini inceleyin.')
    stale = report['recovery']['stale_stages']
    local = [s for s in stale if s in ('source', 'test', 'build', 'sign')]
    if not local:
        return {'dropped_from': None, 'kept': report['recovery']['reusable_stages']}
    with operation_scope(path, operation=local[0]):
        invalidate(path, local[0])
    return {'dropped_from': local[0], 'kept': report['recovery']['reusable_stages']}


def require_reviewed_candidate(job, *, app, version=None, trusted_key=None):
    """UI adoption gate; mutation entry points retain their own leased checks."""
    result = review_managed_job(job, app=app, version=version, trusted_key=trusted_key)
    if result['operation_status']['marker_present']:
        raise ValueError('İş kullanımda veya kesilmiş; önce işlem kilidini inceleyin.')
    if result['recovery']['verified_prefix'][:3] != ['source', 'test', 'build']:
        raise ValueError('Kaynak, test ve paket kanıtları doğrulanamadı: ' + '; '.join(result['issues']))
    return result
