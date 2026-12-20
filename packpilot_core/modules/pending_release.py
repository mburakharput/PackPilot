"""Resume verified Setup candidates without retaining a source-selection context."""
from pathlib import Path


def candidates(config):
    saved = config.get('pending_release_candidates', [])
    rows = saved if isinstance(saved, list) else []
    legacy = config.get('pending_release_setup')
    if isinstance(legacy, dict):
        rows = [*rows, legacy]
    result = {}
    for item in rows:
        if isinstance(item, dict) and all(isinstance(item.get(key), str) and item[key]
                                          for key in ('artifact', 'app', 'sha256')):
            result.setdefault((item['app'], item['sha256']), item)
    return list(result.values())


def remember(config, candidate):
    previous = candidates(config)
    remaining = [item for item in previous
                 if (item['app'], item['sha256']) != (candidate['app'], candidate['sha256'])]
    latest = [candidate, *remaining]
    if latest == previous and 'pending_release_setup' not in config:
        return False
    config['pending_release_candidates'] = latest
    config.pop('pending_release_setup', None)
    return True


def finish(config, app, digest):
    previous = candidates(config)
    remaining = [item for item in previous if (item['app'], item['sha256']) != (app, digest)]
    if remaining == previous:
        return False
    config['pending_release_candidates'] = remaining
    config.pop('pending_release_setup', None)
    return True


def label(candidate):
    return f"{Path(candidate['artifact']).name} · {candidate['app']} · {candidate['sha256'][:10]}"


def draft_key(app, digest):
    return f'{app}:{digest}'
