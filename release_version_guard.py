"""Fail-closed monotonic version check against stable releases in the target repo."""
import json
import re
from common_release_layout import layout
from release_remote_integrity import gh

VERSION = re.compile(r"\d+\.\d+\.\d+(?:\.\d+)?\Z")


def _version_tuple(value):
    if not isinstance(value, str) or not VERSION.fullmatch(value):
        return None
    parts = tuple(map(int, value.split('.')))
    return parts + (0,) * (4 - len(parts))


def latest_stable_version(app, *, api=gh):
    info = layout(app, '0.0.0')
    try:
        response = api('api', '--paginate', '--slurp',
                       f'repos/{info.release_repository}/releases?per_page=100')
    except Exception as exc:
        raise ValueError('Mevcut kararlı sürümler doğrulanamadı; yayın kilitlendi') from exc
    try:
        releases = json.loads(response)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError('Mevcut kararlı sürümler okunamadı; yayın kilitlendi') from exc
    if not isinstance(releases, list):
        raise ValueError('GitHub sürüm listesi geçersiz; yayın kilitlendi')
    if releases and all(isinstance(page, list) for page in releases):
        releases = [item for page in releases for item in page]
    if any(not isinstance(item, dict) for item in releases):
        raise ValueError('GitHub sürüm listesi geçersiz; yayın kilitlendi')

    prefix = layout(app, '0.0.0').tag[:-5]
    stable = []
    for item in releases:
        tag = item.get('tag_name', '')
        if item.get('draft') is True or item.get('prerelease') is True or not isinstance(tag, str) or not tag.startswith(prefix):
            continue
        version = _version_tuple(tag[len(prefix):])
        if version is not None:
            stable.append(version)
    return max(stable) if stable else None


def require_newer(app, version, *, api=gh):
    proposed = _version_tuple(version)
    if proposed is None:
        raise ValueError('Karşılaştırılabilir sürüm biçimi gerekli; yayın kilitlendi')
    current = latest_stable_version(app, api=api)
    if current is not None and proposed <= current:
        display = current[:-1] if current[-1] == 0 else current
        current_text = '.'.join(map(str, display))
        raise ValueError(f'Yeni sürüm mevcut kararlı sürümden ileri olmalı (mevcut: {current_text})')
    return {'allowed': True, 'latest_stable': current}


def require_plan_newer(data, *, api=gh):
    return require_newer(data['app'], data['version'], api=api)
