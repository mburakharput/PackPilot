"""Read-only per-app evidence dashboard; does not grant publishing permission.

A verified receipt is a historical statement. A SHA-256 file must still exist
and match at inspection time; signing and release receipts remain separate.
"""
from collections import defaultdict
from operation_history import OperationHistory

FILE = 'sha256-only-not-signature-or-publication'
SIGN = 'verified-ed25519-signature'
REMOTE = 'verified-remote-release'


def summarize(queue_path, app=None):
    history = OperationHistory(queue_path)
    jobs = history.jobs(app)
    entries = history.evidence()
    by_job = defaultdict(list)
    for entry in entries:
        by_job[entry.get('job_id')].append(entry)
    groups = defaultdict(list)
    for job in jobs:
        groups[job['app']].append(job)
    result = []
    for app_id in sorted(groups):
        app_jobs = groups[app_id]
        completed = [j for j in app_jobs if j['status'] == 'completed']
        evidence = [(j, e) for j in completed for e in by_job[j['id']]
                    if e.get('app') == app_id and e.get('attempt') == j.get('attempt')]
        files = []
        for _, item in evidence:
            if item.get('scope') == FILE:
                try:
                    if history.verify_file(item):
                        files.append(item)
                except (OSError, KeyError, TypeError, ValueError):
                    pass
        hashes = {e['sha256'] for e in files}
        signatures = [e for _, e in evidence if e.get('scope') == SIGN and e.get('sha256') in hashes]
        published = [e for _, e in evidence if e.get('scope') == REMOTE
                     and not e.get('draft') and e.get('sha256') in hashes]
        drafts = [e for _, e in evidence if e.get('scope') == REMOTE
                  and e.get('draft') and e.get('sha256') in hashes]
        last = app_jobs[0]
        missing = []
        if not completed:
            missing.append('Tamamlanan işlem kaydı')
        if not files:
            missing.append('Geçerli paket SHA-256 kanıtı')
        if not signatures:
            missing.append('Doğrulanmış Ed25519 imzası')
        if not published:
            missing.append('Doğrulanmış yayımlanmış GitHub sürümü')
        missing.append('Bağımsız kurulum/güncelleme testi ve yayın onayı bu panelde doğrulanmıyor')
        result.append({'app': app_id, 'last_operation': last['operation'],
                       'last_status': last['status'], 'last_updated': last.get('updated_at', ''),
                       'completed_jobs': len(completed), 'file_count': len(files),
                       'signature_count': len(signatures), 'published_count': len(published),
                       'draft_count': len(drafts), 'missing': missing,
                       'ready_to_publish': False})
    return result
