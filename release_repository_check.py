"""Verify the actual Public target before any GitHub release mutation."""
import json
from release_center_profiles import validate_repository

# Read-only GitHub identity check on 2026-11-09 confirmed both names refer to
# repository 1432141709. No arbitrary redirect may change the release target.
SHARED_ALIASES = frozenset({'mburakharput/uygulama-guncellemeleri',
                            'mburakharput/software-releases'})
SHARED_ID = 1432141709


def require_public_target(data, *, api):
    repository = validate_repository(data['repository'])
    try:
        result = json.loads(api('api', f'repos/{repository}'))
    except Exception as exc:
        raise ValueError('Public yayın deposu doğrulanamadı; işlem durduruldu') from exc
    if (not isinstance(result, dict) or result.get('private') is not False
            or result.get('archived') is not False or result.get('disabled') is True):
        raise ValueError('Yayın deposu Public, etkin ve arşivlenmemiş olmalı')
    actual = validate_repository(result.get('full_name'))
    if repository.casefold() in SHARED_ALIASES:
        if actual.casefold() not in SHARED_ALIASES or type(result.get('id')) is not int or result['id'] != SHARED_ID:
            raise ValueError('Ortak yayın deposunun kalıcı GitHub kimliği uyuşmuyor')
    elif repository.casefold() != actual.casefold():
        raise ValueError('GitHub yönlendirmesi başka bir yayın deposuna gidiyor')
    source = str(data.get('source_repository', '')).casefold()
    if actual.casefold() == source or actual.casefold() in SHARED_ALIASES and source in SHARED_ALIASES:
        raise ValueError('Kaynak deposu yayın deposu olarak kullanılamaz')
    return {'repository': actual, 'id': result.get('id'), 'public': True}
