"""Fail-closed monotonic version check against stable releases in the target repo."""
import json
import re
from common_release_layout import layout, tag_prefix
from release_remote_integrity import gh

VERSION = re.compile(r"\d+\.\d+\.\d+(?:\.\d+)?\Z")


def _version_tuple(value):
    if not isinstance(value, str) or not VERSION.fullmatch(value):
        return None
    parts = tuple(map(int, value.split('.')))
    return parts + (0,) * (4 - len(parts))


def version_from_tag(app, tag):
    """Read known historical capitalization variants, never another app's prefix."""
    prefix = layout(app, '0.0.0').tag[:-5]
    if not isinstance(tag, str) or not tag.casefold().startswith(prefix.casefold()):
        return None
    version = tag[len(prefix):]
    return version if VERSION.fullmatch(version) else None


def release_history(app, *, api=gh, repository=None):
    info = layout(app, '0.0.0')
    if repository is not None and repository.casefold() != info.release_repository.casefold():
        raise ValueError('Yayın deposu doğrulama sırasında değişti.')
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
    return releases


class ExistingReleaseError(ValueError):
    """An application release already exists in the verified repository."""


def require_first_release(app, *, api=gh, repository=None, manifest_app='', target_prefix=None):
    prefixes = [tag_prefix(layout(app, '0.0.0').tag, '0.0.0').casefold()]
    if target_prefix:
        prefixes.append(target_prefix.casefold())
    for release in release_history(app, api=api, repository=repository):
        tag = release.get('tag_name')
        if not isinstance(tag, str):
            raise ValueError('GitHub sürüm etiketi doğrulanamadı.')
        if release.get('draft') is True:
            continue
        version = tag.casefold().removeprefix('v')
        legacy = False
        if manifest_app and VERSION.fullmatch(version):
            product = manifest_app.casefold()
            assets = release.get('assets')
            if not isinstance(assets, list):
                raise ValueError('Önceki GitHub yayın dosyaları doğrulanamadı.')
            names = [item.get('name') for item in assets if isinstance(item, dict)]
            if len(names) != len(assets) or any(not isinstance(name, str) for name in names):
                raise ValueError('Önceki GitHub yayın dosyaları doğrulanamadı.')
            legacy = any(re.fullmatch(rf'{re.escape(product)}-(?:setup-{re.escape(version)}|{re.escape(version)}-setup)(?:-[\w.-]+)?\.exe',
                                     name.casefold()) for name in names)
        if tag.casefold().startswith(tuple(prefixes)) or legacy:
            raise ExistingReleaseError('Bu uygulamanın GitHub yayın geçmişi var. Mevcut sürümün güncellemesini seçin.')


def stable_releases(app, *, api=gh, repository=None, target_prefix=None):
    stable = []
    for item in release_history(app, api=api, repository=repository):
        tag = item.get('tag_name')
        text = version_from_tag(app, tag)
        if text is None and target_prefix and isinstance(tag, str) and tag.casefold().startswith(target_prefix.casefold()):
            suffix = tag[len(target_prefix):]
            text = suffix if VERSION.fullmatch(suffix) else None
        if text is None:
            continue
        if type(item.get('draft')) is not bool or type(item.get('prerelease')) is not bool:
            raise ValueError('GitHub sürüm durumu doğrulanamadı; yayın kilitlendi')
        if item['draft'] or item['prerelease']:
            continue
        version = _version_tuple(text)
        if version is not None:
            stable.append((version, text, item))
    return stable


def latest_stable_version(app, *, api=gh, **scope):
    return max((version for version, _, _ in stable_releases(app, api=api, **scope)), default=None)


def require_newer(app, version, *, api=gh, **scope):
    proposed = _version_tuple(version)
    if proposed is None:
        raise ValueError('Karşılaştırılabilir sürüm biçimi gerekli; yayın kilitlendi')
    current = latest_stable_version(app, api=api, **scope)
    if current is not None and proposed <= current:
        display = current[:-1] if current[-1] == 0 else current
        current_text = '.'.join(map(str, display))
        raise ValueError(f'Yeni sürüm mevcut kararlı sürümden ileri olmalı (mevcut: {current_text})')
    return {'allowed': True, 'latest_stable': current}


def require_plan_newer(data, *, api=gh):
    return require_newer(data['app'], data['version'], api=api, repository=data.get('repository'),
                         target_prefix=tag_prefix(data['tag'], data['version']) if 'tag' in data else None)
