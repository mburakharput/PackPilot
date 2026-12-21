"""Resolve GitHub release repository identity without trusting mutable names.

Never authenticates, writes credentials, creates a release or follows redirects.
"""
import json
import re
import shutil
import subprocess

NAME = re.compile(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z')


def validate_id(value):
    if type(value) is not int or value <= 0 or value > 2**63 - 1:
        raise ValueError('GitHub sayısal depo kimliği geçersiz')
    return value


def resolve_id(repository_id, *, run=subprocess.run, which=shutil.which):
    """Resolve the current full_name by GitHub's immutable repository ID.

    Fail closed on unavailable API, missing permissions, deletion and transfers.
    """
    validate_id(repository_id)
    executable = which('gh')
    if not executable:
        raise ValueError('GitHub CLI bulunamadı; yayın deposu doğrulanamadı')
    try:
        result = run([executable, 'api', f'repositories/{repository_id}'],
                     capture_output=True, text=True, encoding='utf-8',
                     errors='replace', timeout=20, check=False,
                     creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError('GitHub depo kimliği doğrulanamadı') from exc
    if result.returncode != 0:
        raise ValueError('Kayıtlı GitHub yayın deposuna erişilemiyor; işlem durduruldu')
    try:
        data = json.loads(result.stdout)
    except (ValueError, TypeError) as exc:
        raise ValueError('GitHub depo kimliği yanıtı geçersiz') from exc
    if not isinstance(data, dict) or type(data.get('id')) is not int or data['id'] != repository_id:
        raise ValueError('GitHub depo kimliği uyuşmuyor')
    name = data.get('full_name')
    if not isinstance(name, str) or not NAME.fullmatch(name) or '..' in name:
        raise ValueError('GitHub depo adı geçersiz')
    if type(data.get('private')) is not bool:
        raise ValueError('GitHub depo görünürlüğü doğrulanamadı')
    if data.get('archived') or data.get('disabled'):
        raise ValueError('Arşivlenmiş veya devre dışı depoya yayın yapılamaz')
    return {'id': repository_id, 'repository': name, 'private': data.get('private') is True,
            'owner_id': (data.get('owner') or {}).get('id')}
