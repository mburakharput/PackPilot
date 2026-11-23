"""Historical GitHub assertions exercised against the source-neutral resolver.

Test-only old call signature for long-lived golden tests; no production
identity policy or fallback rule is implemented here.
"""
from source_profile_pipeline import resolve_card_profile


def legacy_card(repository, paths, read):
    profile = resolve_card_profile(paths, read)
    profile.setdefault('name', repository.split('/')[-1])
    profile.setdefault('icon', '')
    profile.setdefault('version', '')
    profile.setdefault('technology', 'Belirlenemedi')
    profile.setdefault('app_id', '')
    profile['repository'] = repository
    profile['url'] = 'https://github.com/' + repository
    profile['kind'] = ('extension' if profile['technology'] == 'Tarayıcı eklentisi' else 'windows')
    return profile
