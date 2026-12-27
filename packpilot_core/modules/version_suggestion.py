"""Read stable release tags from the common repository; never mutate GitHub."""
import json
import re
from common_release_layout import layout
from release_remote_integrity import gh


def suggest(app, *, api=gh, increment='patch', fallback=None):
    if increment not in ('major', 'minor', 'patch'):
        raise ValueError('Sürüm artış türü geçersiz')
    info = layout(app, '0.0.0')
    prefix = info.tag[:-5]
    releases = json.loads(api('api', '--paginate', '--slurp', f'repos/{info.release_repository}/releases?per_page=100'))
    if releases and isinstance(releases[0], list):
        releases = [item for page in releases for item in page]
    versions = []
    for item in releases:
        tag = item.get('tag_name', '')
        if item.get('draft') or item.get('prerelease') or not tag.startswith(prefix):
            continue
        value = tag[len(prefix):]
        if re.fullmatch(r'\d+\.\d+\.\d+', value):
            versions.append(tuple(map(int, value.split('.'))))
    if not versions:
        candidate = str(fallback or '').strip()
        if re.fullmatch(r'\d+\.\d+\.\d+', candidate):
            return candidate
        raise ValueError('Bu uygulama için henüz yayınlanmış kararlı sürüm bulunamadı.')
    major, minor, patch = max(versions)
    if increment == 'major':
        return f'{major + 1}.0.0'
    if increment == 'minor':
        return f'{major}.{minor + 1}.0'
    return f'{major}.{minor}.{patch + 1}'
