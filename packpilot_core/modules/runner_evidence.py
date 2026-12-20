"""Read-only GitHub workflow run/job evidence inspection.

GitHub job metadata is operational evidence, not a signed attestation.
Never turn reported job success into proof of runner isolation, smoke-test
semantics, code integrity or publication authorization.
"""
import json
import re
import subprocess

from github_sync import REPOSITORIES

_SHA = re.compile(r'^[a-fA-F0-9]{40}$')


def inspect_build_evidence(app, run_id, commit, *, call=None):
    if app not in REPOSITORIES or type(run_id) is not int or run_id < 1:
        raise ValueError('Uygulama veya işlem kimliği geçersiz')
    if not isinstance(commit, str) or not _SHA.fullmatch(commit):
        raise ValueError('Geçersiz Git commit')
    repo = REPOSITORIES[app]
    call = call or subprocess.run

    def get(path):
        try:
            p = call(['gh', 'api', '--method', 'GET', path], capture_output=True,
                     text=True, timeout=40, check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise RuntimeError('GitHub kanıt sorgusu başarısız') from None
        if p.returncode:
            raise RuntimeError('GitHub kanıtına erişilemiyor')
        try:
            data = json.loads(p.stdout)
        except (ValueError, TypeError):
            raise RuntimeError('GitHub kanıtı geçersiz') from None
        if not isinstance(data, dict):
            raise RuntimeError('GitHub kanıtı geçersiz')
        return data

    run = get(f'repos/{repo}/actions/runs/{run_id}')
    if (run.get('id') != run_id or run.get('event') != 'workflow_dispatch' or
        run.get('status') != 'completed' or run.get('conclusion') != 'success' or
        str(run.get('head_sha', '')).lower() != commit.lower()):
        raise ValueError('Derleme ve commit doğrulanamadı')
    jobs = []
    page = 1
    while True:
        response = get(f'repos/{repo}/actions/runs/{run_id}/jobs?per_page=100&page={page}')
        batch = response.get('jobs')
        if not isinstance(batch, list):
            raise RuntimeError('GitHub iş kanıtı geçersiz')
        if page == 11:
            raise RuntimeError('GitHub iş sayısı güvenlik sınırını aştı')
        jobs.extend(batch)
        if len(batch) < 100:
            break
        page += 1
    if not jobs:
        raise ValueError('Derleme işi bulunamadı')
    results = []
    for job in jobs:
        if not isinstance(job, dict) or job.get('run_id') != run_id:
            raise ValueError('İş kimliği uyuşmuyor')
        if job.get('status') != 'completed' or job.get('conclusion') != 'success':
            raise ValueError('Başarısız veya eksik iş mevcut')
        labels = job.get('labels')
        if not isinstance(labels, list) or not all(isinstance(x, str) for x in labels):
            raise ValueError('Runner etiketleri eksik')
        normalized = {x.lower() for x in labels}
        if not {'self-hosted', 'windows', 'x64', 'paketleme-merkezi'} <= normalized:
            raise ValueError('Beklenen özel Windows runner kullanılmamış')
        steps = job.get('steps')
        if not isinstance(steps, list) or not steps:
            raise ValueError('İş adımları eksik')
        if any(not isinstance(s, dict) or s.get('status') != 'completed' or
               s.get('conclusion') != 'success' for s in steps):
            raise ValueError('Eksik veya başarısız iş adımı mevcut')
        results.append({'job_id': job.get('id'), 'runner_labels_verified': True,
                        'completed_steps': len(steps)})
    return {'app': app, 'repository': repo, 'run_id': run_id,
            'commit': commit.lower(), 'observed_success': True,
            'job_metadata': results, 'read_only': True,
            'trusted_attestation': False, 'runner_isolation_proven': False,
            'smoke_test_proven': False, 'signing_allowed': False,
            'release_eligible': False, 'dispatched': False, 'published': False}
