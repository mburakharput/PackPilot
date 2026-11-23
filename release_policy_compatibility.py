"""Fail-closed comparison between the installed update trust policy and a planned release.

Repository IDs are authoritative only if both sides contain authenticated IDs.
A new local selection cannot move already installed legacy updater clients.
No network, signing, key writes, or publishing happens here.
"""
from release_center_profiles import validate_repository
from release_repository_identity import validate_id


def assess(policy, destination, *, target_repository_id=None):
    """Return a detailed decision; never mistake policy migration for authorization."""
    old_name = validate_repository(policy['repository'])
    new_name = validate_repository(destination)
    old_id = policy.get('repository_id')
    if old_id is not None:
        validate_id(old_id)
    if target_repository_id is not None:
        validate_id(target_repository_id)
    # Two pinned identities are the only sound proof of a renamed repo.
    if old_id is not None and target_repository_id is not None:
        same = old_id == target_repository_id
        reason = ('Aynı GitHub depo kimliği doğrulandı.' if same else
                  'Yayın deposunun GitHub ID değeri değişti; kurulu sürümlere imzalı geçiş gerekir.')
    elif old_name.casefold() == new_name.casefold() and (old_id is None or target_repository_id is not None):
        # When the old policy pins an ID, a name alone cannot prove continuity.
        same = True
        reason = 'Güncelleme deposunun adı aynı; kurulu eski istemci adresi korunuyor.'
    else:
        same = False
        reason = ('Eski güncelleyici depo kimliği olmadan depo adını izliyor; '
                  'yeni ad veya yeni depo bu istemci için güvenli geçiş kanıtı değildir.')
    return {'compatible': same, 'migration_required': not same, 'reason': reason,
            'previous_repository': old_name, 'selected_repository': new_name,
            'previous_id': old_id, 'selected_id': target_repository_id}


def require_compatible(policy, destination, *, target_repository_id=None):
    result = assess(policy, destination, target_repository_id=target_repository_id)
    if not result['compatible']:
        raise ValueError(result['reason'])
    return result
