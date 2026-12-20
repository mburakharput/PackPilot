"""Fail-closed, read-only readiness checks for a future manual build dispatch.

No workflow dispatch, registration, publish or key access happens here.
"""
import re
from runner_workflow_policy import validate_workflow_text
from github_sync import REPOSITORIES

SHA = re.compile(r'^[0-9a-fA-F]{40}$')


def check_dispatch_readiness(app, *, commit_sha, workflow_text, runner, repo_private, repo_admin):
    if app not in REPOSITORIES:
        raise ValueError('Bilinmeyen uygulama')
    if not SHA.fullmatch(commit_sha):
        raise ValueError('Tam 40 haneli Git commit SHA gerekli')
    if repo_private is not True or repo_admin is not True:
        raise ValueError('Özel depo ve yönetici yetkisi gerekli')
    policy = validate_workflow_text(workflow_text)
    if not isinstance(runner, dict):
        raise ValueError('Runner bilgisi eksik')
    labels = runner.get('labels')
    labels = {item.get('name') for item in labels if isinstance(item, dict)} if isinstance(labels, list) else set()
    required = {'self-hosted', 'Windows', 'X64', 'paketleme-merkezi'}
    if not required.issubset(labels) or runner.get('status') != 'online' or runner.get('busy') is not False:
        raise ValueError('Uygun, çevrimiçi ve boşta Windows runner bulunamadı')
    return {'ready_for_manual_dispatch': True, 'repository': REPOSITORIES[app],
            'commit_sha': commit_sha.lower(), 'runner_id': runner.get('id'),
            'workflow_jobs': policy['job_count'], 'dispatched': False,
            'published': False}
