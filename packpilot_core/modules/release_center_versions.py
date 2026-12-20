"""Read-only GitHub inventory, scoped to the application's exact tag namespace."""
import json
import subprocess

from common_release_layout import layout
from release_version_guard import version_from_tag


def list_versions(app, *, run=None):
    target = layout(app, '0.0.0')
    command = ['gh', 'api', '--paginate', '--slurp',
               f'repos/{target.release_repository}/releases?per_page=100']
    raw = (run or subprocess.run)(command, check=True, capture_output=True,
                                 text=True, encoding='utf-8', timeout=60,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
    pages = json.loads(raw)
    if not isinstance(pages, list) or not all(isinstance(p, list) for p in pages):
        raise ValueError('GitHub sürüm listesi doğrulanamadı')
    results, seen = [], set()
    for release in (item for page in pages for item in page):
        if not isinstance(release, dict):
            raise ValueError('GitHub sürüm kaydı geçersiz')
        tag = release.get('tag_name')
        version = version_from_tag(app, tag)
        if version is None:
            continue  # Other applications in the common Software-Releases repository.
        if (type(release.get('draft')) is not bool or type(release.get('prerelease')) is not bool
                or type(release.get('id')) is not int or not isinstance(release.get('assets'), list)):
            raise ValueError('GitHub sürüm durum bilgisi eksik')
        if tag in seen:
            raise ValueError('Yinelenen GitHub sürüm etiketi')
        seen.add(tag)
        files = []
        for asset in release['assets']:
            if isinstance(asset, dict) and isinstance(asset.get('name'), str):
                files.append({'name': asset['name'], 'size': asset.get('size'),
                              'digest': asset.get('digest')})
        results.append({'version': version, 'tag': tag, 'draft': release['draft'],
                        'prerelease': release['prerelease'], 'id': release['id'],
                        'repository': target.release_repository,
                        'assets': len(release['assets']),
                        'files': files, 'published_at': release.get('published_at'),
                        'integrity_verified': False})
    return sorted(results, key=lambda item: tuple(map(int, item['version'].split('.'))), reverse=True)
