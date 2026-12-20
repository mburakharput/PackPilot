"""Read-only discovery of managed release jobs for an explicit application.

A managed job's own ledger is checked before it is shown; labels are not
trust assertions and all release actions validate the job again.
"""
from pathlib import Path
from common_job_workspace import validate


STEP_LABELS = {
    'source': 'Kaynak hazır', 'test': 'Test tamamlandı',
    'build': 'Paket oluşturuldu', 'sign': 'İmzalandı',
    'draft': 'Taslak oluşturuldu', 'publish': 'Yayımlandı',
    'remote_verify': 'Uzak doğrulama tamamlandı',
}


def list_managed_jobs(jobs_directory, app):
    """Only return verified owned jobs for *app*, never silently choose one."""
    jobs_directory = Path(jobs_directory)
    if jobs_directory.name != 'Jobs' or jobs_directory.is_symlink() or not jobs_directory.is_dir():
        return []
    results = []
    for candidate in sorted(jobs_directory.glob('job-*')):
        try:
            if not candidate.is_dir() or candidate.is_symlink():
                continue
            path, owner = validate(candidate, app=app)
            from packpilot_core.services.job_review import review_managed_job
            evidence = review_managed_job(path, app=app, version=owner['version'])
            status = evidence['operation_status']
            recovery = evidence['recovery']
            completed = recovery['verified_prefix']
            last = STEP_LABELS[completed[-1]] if completed else 'Kanıt doğrulaması gerekli'
            if evidence['remote_verification_required']:
                last += ' · Uzak durum yeniden doğrulanmalı'
            if status['marker_present']:
                last += ' · İşlem kilidi incelemesi gerekli'
            results.append({
                'path': str(path), 'app': owner['app'],
                'version': owner['version'], 'stage': last,
                'steps': tuple(completed),
                'recorded_steps': evidence['recorded_steps'],
                'issues': evidence['issues'], 'recovery': recovery,
                'operation_status': status, 'job_identity': evidence['job_identity'],
            })
        except (ValueError, OSError, KeyError, TypeError):
            # Invalid evidence must not be offered as a reusable job.
            continue
    return results


def list_contract_handoffs(queue, receipt_directory, *, verifiers):
    """Read-only candidates from the shared contract queue.

    Each result has been checked against the current on-disk outputs AND the
    caller-supplied cryptographic family verifiers. Does not upload/publish.
    """
    from contract_queue_bridge import OPERATION, verified_publishing_handoff
    candidates = []
    for job in queue.list():
        if job['operation'] != OPERATION or job['status'] != 'completed':
            continue
        try:
            validated = verified_publishing_handoff(
                queue, receipt_directory, job['id'], verifiers=verifiers)
            candidates.append({'id': job['id'], 'app': job['app'],
                               'version': validated['contract']['target_version'],
                               'effective_contract': validated['contract']['effective'],
                               'asset_roles': tuple(validated['assets']),
                               'publishable': False})
        except (ValueError, OSError, KeyError, TypeError):
            continue
    return candidates
