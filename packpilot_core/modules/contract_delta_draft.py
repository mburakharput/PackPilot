"""Sözleşmeli delta-only GitHub *taslağı* (resmî yayın yapmaz).

A local contract handoff is not an authorization. Every invocation rechecks the
queue receipt, signed payload, pinned destination and all source bytes. The
remote draft is never overwritten or published, even on retry/failure.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path

from build_contracts import DELIVERABLES
from contract_queue_bridge import verified_publishing_handoff
from release_remote_integrity import gh
from release_repository_identity import resolve_id, validate_id
from secure_update import no_links

_SAFE_TAG = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,159}\Z')


def _digest(path):
    hasher = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            hasher.update(block)
    return hasher.hexdigest()


def _assets(handoff):
    contract = handoff['contract']
    if contract['effective'] != 'DELTA_ONLY' or tuple(contract['outputs']) != ('delta',):
        raise ValueError('Yalnızca DELTA_ONLY sözleşmesi bu taslağı kullanabilir')
    paths = handoff['assets']
    if set(paths) != set(DELIVERABLES['delta']):
        raise ValueError('Delta yayın dosya rolleri eksik veya fazla')
    records = []
    for role in DELIVERABLES['delta']:
        path = no_links(Path(paths[role]))
        if not path.is_file() or path.is_symlink() or not path.is_absolute():
            raise ValueError('Güvenli bir yerel delta dosyası gerekli')
        records.append({'role': role, 'name': path.name, 'path': str(path),
                        'size': path.stat().st_size, 'sha256': _digest(path)})
    if (len({x['name'].casefold() for x in records}) != 3
            or not records[0]['name'].endswith('.zip')
            or records[1]['name'] != records[0]['name'][:-4] + '.json'
            or records[2]['name'] != records[1]['name'] + '.sig'):
        raise ValueError('Delta ZIP, manifest ve imza isimleri eşleşmiyor')
    return records


def prepare_delta_draft_plan(queue, receipts, job_id, *, verifiers, repository_id,
                             release_layout=None, repository_resolver=resolve_id):
    """Create a review-only plan from independently verified queue evidence."""
    validated = verified_publishing_handoff(queue, receipts, job_id, verifiers=verifiers)
    contract = validated['contract']
    records = _assets(validated)
    validate_id(repository_id)
    repo = repository_resolver(repository_id)['repository']
    if release_layout is None:
        from common_release_layout import layout
        release_layout = layout
    target = release_layout(contract['app_id'], contract['target_version'])
    if repo.casefold() != target.release_repository.casefold():
        raise ValueError('Sabit GitHub depo kimliği uygulamanın yayın deposuyla eşleşmiyor')
    if not isinstance(target.tag, str) or not _SAFE_TAG.fullmatch(target.tag) or '..' in target.tag:
        raise ValueError('GitHub yayın etiketi geçersiz')
    return {'schema': 'contract-delta-draft-v1', 'job_id': job_id,
            'contract': contract, 'repository_id': repository_id,
            'repository': repo, 'tag': target.tag,
            'files': records, 'draft_only': True}


def recheck_delta_draft_plan(plan, queue, receipts, *, verifiers, release_layout=None,
                             repository_resolver=resolve_id):
    if not isinstance(plan, dict) or set(plan) != {
            'schema','job_id','contract','repository_id','repository','tag','files','draft_only'
    } or plan['schema'] != 'contract-delta-draft-v1' or plan['draft_only'] is not True:
        raise ValueError('Sözleşmeli taslak planı değiştirilmiş')
    fresh = prepare_delta_draft_plan(
        queue, receipts, plan['job_id'], verifiers=verifiers,
        repository_id=plan['repository_id'], release_layout=release_layout,
        repository_resolver=repository_resolver)
    if fresh != plan:
        raise ValueError('Taslak planı veya yerel dosyaları değişmiş')
    return fresh


def draft_approval_text(plan):
    if not isinstance(plan, dict) or plan.get('schema') != 'contract-delta-draft-v1':
        raise ValueError('Taslak planı gerekli')
    return (f"TASLAK OLUŞTUR: {plan['contract']['app_id']} "
            f"{plan['contract']['target_version']} · "
            f"{plan['repository']} · {plan['tag']} · DELTA_ONLY")


def _remote(api, plan):
    try:
        data = json.loads(api('api', f"repos/{plan['repository']}/releases/tags/{plan['tag']}"))
    except subprocess.CalledProcessError as exc:
        if '404' in str(getattr(exc, 'stderr', '') or ''):
            return None
        raise
    if (not isinstance(data, dict) or data.get('tag_name') != plan['tag']
            or type(data.get('draft')) is not bool or type(data.get('prerelease')) is not bool
            or not isinstance(data.get('assets'), list)):
        raise ValueError('GitHub taslak kimliği doğrulanamadı')
    if not data['draft'] or data['prerelease']:
        raise ValueError('Yayımlanmış/ön sürüm üzerine delta taslağı yazılamaz')
    return data


def _verify_remote(plan, api):
    remote = _remote(api, plan)
    if remote is None:
        raise ValueError('GitHub taslağı bulunamadı')
    files = plan['files']
    remote_names = [x.get('name') for x in remote['assets']]
    if len(remote_names) != len(files) or set(remote_names) != {x['name'] for x in files}:
        raise ValueError('Taslak dosya listesi beklenenle uyuşmuyor')
    with tempfile.TemporaryDirectory(prefix='packpilot-delta-verify-') as folder:
        api('release', 'download', plan['tag'], '--repo', plan['repository'], '--dir', folder)
        for item in files:
            file = Path(folder) / item['name']
            if file.is_symlink() or not file.is_file() or file.stat().st_size != item['size'] or _digest(file) != item['sha256']:
                raise ValueError('GitHub delta dosyası bütünlüğü uyuşmuyor: ' + item['name'])
    return {'draft_verified': True, 'published': False, 'repository': plan['repository'],
            'tag': plan['tag'], 'files': {x['name']: x['sha256'] for x in files}}


def stage_delta_draft(plan, queue, receipts, *, verifiers, approval, api=gh,
                      release_layout=None, repository_resolver=resolve_id):
    """Explicitly authorized *draft* creation only; never issue release edit/publish.

    Existing populated drafts are never overwritten. A fully matching draft may
    be rechecked for idempotent recovery; partial drafts require manual review.
    """
    recheck_delta_draft_plan(plan, queue, receipts, verifiers=verifiers,
                             release_layout=release_layout,
                             repository_resolver=repository_resolver)
    if approval != draft_approval_text(plan):
        raise ValueError('Bu uygulama/sürüm/depo için açık taslak onayı gerekli')
    current = _remote(api, plan)
    if current is not None:
        if current['assets']:
            return _verify_remote(plan, api)
    else:
        api('release', 'create', plan['tag'], '--repo', plan['repository'],
            '--draft', '--title', f"{plan['contract']['app_id']} {plan['contract']['target_version']}",
            '--notes', 'İmzalı delta güncellemesi. Önceki uyumlu sürüm gereklidir.')
        current = _remote(api, plan)
        if current is None or current['assets']:
            raise ValueError('GitHub yeni taslak durumu doğrulanamadı')
    # Hash again just before transfer; a tampered file cannot be uploaded.
    for item in plan['files']:
        file = no_links(Path(item['path']))
        if file.stat().st_size != item['size'] or _digest(file) != item['sha256']:
            raise ValueError('Yükleme öncesi delta dosyası değiştirildi')
    api('release', 'upload', plan['tag'], *(x['path'] for x in plan['files']),
        '--repo', plan['repository'])
    return _verify_remote(plan, api)
