"""Local, secret-free application to release-repository mappings.

A mapping is *configuration*, not permission to upload or publish. Existing
signed release evidence gates remain authoritative.
"""
import json
import os
import re
import tempfile
from pathlib import Path

REPOSITORY_PATTERN = re.compile(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z')
APP_PATTERN = re.compile(r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*\Z')
DEFAULT_PUBLIC_REPOSITORY = 'mburakharput/uygulama-guncellemeleri'


def validate_repository(repository):
    if not isinstance(repository, str) or not REPOSITORY_PATTERN.fullmatch(repository):
        raise ValueError('GitHub deposu owner/repo biçiminde olmalı')
    if '..' in repository or repository.startswith(('.', '-')):
        raise ValueError('GitHub depo adı geçersiz')
    return repository


def configured_mapping(path):
    path = Path(path)
    if not path.exists():
        return {'schema': 1, 'default_public_repository': DEFAULT_PUBLIC_REPOSITORY, 'applications': {}}
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError('Yayın Merkezi yapılandırması okunamadı') from exc
    if not isinstance(data, dict) or data.get('schema') != 1:
        raise ValueError('Yayın Merkezi yapılandırma sürümü geçersiz')
    default = validate_repository(data.get('default_public_repository'))
    apps = data.get('applications')
    if not isinstance(apps, dict):
        raise ValueError('Yayın Merkezi uygulama kayıtları geçersiz')
    for app, repo in apps.items():
        if not isinstance(app, str) or not APP_PATTERN.fullmatch(app):
            raise ValueError('Uygulama kimliği geçersiz')
        validate_repository(repo)
    return {'schema': 1, 'default_public_repository': default, 'applications': apps}


def target_for(path, app, source_repository=None):
    if not isinstance(app, str) or not APP_PATTERN.fullmatch(app):
        raise ValueError('Uygulama kimliği geçersiz')
    data = configured_mapping(path)
    target = data['applications'].get(app, data['default_public_repository'])
    if source_repository and target.casefold() == source_repository.casefold():
        raise ValueError('Kaynak deposu yayın deposuyla aynı olamaz')
    return target


def save_mapping(path, *, default=None, app=None, repository=None, source_repository=None):
    """Save configuration atomically. Never call GitHub or mutate releases."""
    path = Path(path)
    data = configured_mapping(path)
    if default is not None:
        data['default_public_repository'] = validate_repository(default)
    if app is not None:
        if not isinstance(app, str) or not APP_PATTERN.fullmatch(app):
            raise ValueError('Uygulama kimliği geçersiz')
        if repository is None:
            data['applications'].pop(app, None)
        else:
            data['applications'][app] = validate_repository(repository)
    elif repository is not None:
        raise ValueError('Uygulamaya özel depo için uygulama kimliği gerekli')
    if source_repository:
        chosen = data['applications'].get(app, data['default_public_repository']) if app else data['default_public_repository']
        if chosen.casefold() == source_repository.casefold():
            raise ValueError('Kaynak deposu yayın deposuyla aynı olamaz')
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix='.release-profiles-', suffix='.tmp', delete=False) as stream:
            temp = stream.name
            json.dump(data, stream, ensure_ascii=False, indent=2, sort_keys=True)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if temp and os.path.exists(temp):
            os.unlink(temp)
    return data
