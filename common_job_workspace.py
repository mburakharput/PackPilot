"""Managed jobs with an outside ownership ledger and strict deletion boundaries."""
import hashlib
import json
import re
import shutil
import uuid
from pathlib import Path
from recovery_storage import read, write
from common_release_layout import VERSION, layout
from catalog import SELF_APP

GENERIC_VERSION = re.compile(r'[0-9]+(?:\.[0-9]+){1,3}(?:[-+][A-Za-z0-9][A-Za-z0-9.-]{0,62})?\Z')


def _validate_identity(app, version):
    if app not in (SELF_APP, 'generic-project'):
        layout(app, version)
    elif not isinstance(version, str) or not (GENERIC_VERSION if app == 'generic-project' else VERSION).fullmatch(version):
        raise ValueError('Geçersiz sürüm')


def _no_links(path):
    path = Path(path)
    for item in (path, *path.parents):
        if item.is_symlink() or item.is_junction():
            raise ValueError('İş yolunda bağlantı reddedildi')


def create(jobs, app, version):
    _validate_identity(app, version)
    jobs = Path(jobs).absolute()
    _no_links(jobs)
    if jobs.name != 'Jobs':
        raise ValueError('Yönetilen Jobs klasörü gerekli')
    jobs.mkdir(parents=True, exist_ok=True)
    identifier = 'job-' + uuid.uuid4().hex
    path = jobs / identifier
    path.mkdir()
    data = {'schema': 1, 'id': identifier, 'app': app, 'version': version, 'nonce': uuid.uuid4().hex}
    write(path / '.job-owner.json', data, exclusive=True)
    write(jobs / (identifier + '.owner.json'), data, exclusive=True)
    (path / 'source').mkdir()
    (path / 'output').mkdir()
    return path


def validate(path, app=None, version=None):
    path = Path(path).absolute()
    _no_links(path)
    if path.parent.name != 'Jobs' or not re.fullmatch(r'job-[0-9a-f]{32}', path.name):
        raise ValueError('Yönetilmeyen iş yolu')
    data = read(path / '.job-owner.json')
    ledger = read(path.parent / (path.name + '.owner.json'))
    if not data or data != ledger or data.get('id') != path.name or data.get('schema') != 1:
        raise ValueError('İş sahiplik kaydı uyuşmuyor')
    _validate_identity(data['app'], data['version'])
    if app is not None and data['app'] != app or version is not None and data['version'] != version:
        raise ValueError('İş uygulaması veya sürümü uyuşmuyor')
    for name in ('source', 'output'):
        child = path / name
        _no_links(child)
        if not child.is_dir():
            raise ValueError('İş alt klasörü eksik')
    return path, data


def state(path):
    path, owner = validate(path)
    data = read(path / 'job-state.json', {'schema': 1, 'owner': owner, 'steps': {}})
    if data.get('owner') != owner or data.get('schema') != 1:
        raise ValueError('İş durumu başka işe ait')
    return data


def record(path, stage, evidence):
    path, _ = validate(path)
    data = state(path)
    order = ('source', 'test', 'build', 'sign', 'draft', 'publish', 'remote_verify')
    if stage not in order or not evidence:
        raise ValueError('İş aşaması veya kanıtı geçersiz')
    index = order.index(stage)
    for later in order[index:]:
        data['steps'].pop(later, None)
    data['steps'][stage] = evidence
    write(path / 'job-state.json', data)
    return data


def invalidate(path, stage):
    path, _ = validate(path)
    data = state(path)
    order = ('source', 'test', 'build', 'sign', 'draft', 'publish', 'remote_verify')
    for later in order[order.index(stage):]:
        data['steps'].pop(later, None)
    write(path / 'job-state.json', data)


def cleanup(path, verification, *, app, version, remote_checker=None):
    path, owner = validate(path, app, version)
    saved = state(path)['steps'].get('remote_verify')
    if not saved or saved != verification or not saved.get('verified') or saved.get('draft') is not False:
        raise ValueError('Doğrulanmış gerçek yayın kanıtı gerekli')
    if verification.get('app') != app or verification.get('version') != version:
        raise ValueError('Yayın kimliği uyuşmuyor')
    draft = state(path)['steps'].get('draft')
    if not draft or not isinstance(draft.get('plan'), dict):
        raise ValueError('Bu işe bağlı yayın dosyası planı gerekli')
    plan = draft['plan']
    info = layout(app, version)
    if plan.get('app') != app or plan.get('version') != version or plan.get('repository') != info.release_repository or plan.get('tag') != info.tag:
        raise ValueError('Temizlik yayın hedefi uyuşmuyor')
    # Confirm every descendant before the one recursive deletion; refuse reparse points
    # and key material even if a user accidentally copied a key into a managed job.
    for child in path.rglob('*'):
        if child.is_symlink() or child.is_junction() or not child.absolute().is_relative_to(path):
            raise ValueError('İş içinde güvenli olmayan bağlantı')
        if child.suffix.lower() in ('.key', '.pem', '.pfx', '.p12'):
            raise ValueError('Anahtar dosyası bulunan iş silinmedi')
    if remote_checker is None:
        from release_remote_integrity import verify as remote_checker
    # Re-read actual remote bytes now: editing local state must never authorize
    # deletion based solely on invented success booleans.
    if remote_checker(plan, draft=False) != verification:
        raise ValueError('Temizlik öncesi uzak yayın tekrar doğrulanamadı')
    completion_record = path.parent / (path.name + '.completed.json')
    if completion_record.exists() or completion_record.is_symlink():
        raise ValueError('Mevcut tamamlanma kaydı üzerine temizlik yapılamaz')
    from cleanup_support import checked_rmtree, report_failure
    def recheck_owner():
        _, current = validate(path, app, version)
        if current != owner:
            raise ValueError('Temizlik sırasında iş sahipliği değişti')
    try:
        checked_rmtree(path, owner_check=recheck_owner)
    except (OSError, ValueError) as exc:
        report_failure(exc, path)
        raise
    write(completion_record, {'owner': owner, 'verification': verification}, exclusive=True)
    return True
