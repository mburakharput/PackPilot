"""Download and compare every remote asset, including signature and metadata bytes."""
import hashlib
import json
import subprocess
import tempfile
import re
from pathlib import Path
from common_release import recheck


def gh(*args):
    no_console = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    # REST /releases/tags is documented for published releases. gh release view
    # also resolves an authenticated draft by its pending tag.
    if len(args) == 2 and args[0] == 'api':
        match = re.fullmatch(r'repos/([\w.-]+/[\w.-]+)/releases/tags/([^/]+)', args[1])
        if match:
            repository, tag = match.groups()
            command = ['gh', 'release', 'view', tag, '--repo', repository, '--json',
                       'tagName,isDraft,isPrerelease,assets,author,databaseId,url']
            try:
                raw = subprocess.run(command, check=True, capture_output=True, text=True,
                                     encoding='utf-8', timeout=120, creationflags=no_console).stdout
            except subprocess.CalledProcessError as exc:
                if 'release not found' not in (exc.stderr or '').casefold():
                    raise
                # A not-found release must not conceal an inaccessible repo or
                # authentication/network error before a later remote mutation.
                subprocess.run(['gh', 'api', f'repos/{repository}'], check=True,
                               capture_output=True, text=True, encoding='utf-8', timeout=120, creationflags=no_console)
                raise subprocess.CalledProcessError(exc.returncode, command,
                                                    stderr='HTTP 404 Not Found') from exc
            data = json.loads(raw)
            if (not isinstance(data, dict) or data.get('tagName') != tag
                    or type(data.get('isDraft')) is not bool
                    or type(data.get('isPrerelease')) is not bool
                    or type(data.get('databaseId')) is not int
                    or not isinstance(data.get('assets'), list)):
                raise ValueError('GitHub sürüm/taslak yanıtı doğrulanamadı')
            return json.dumps({'id': data['databaseId'], 'tag_name': tag,
                               'draft': data['isDraft'], 'prerelease': data['isPrerelease'],
                               'assets': data['assets'], 'author': data.get('author'),
                               'html_url': data.get('url')})
    return subprocess.run(['gh', *args], check=True, capture_output=True, text=True, encoding='utf-8',
                          creationflags=no_console, timeout=600).stdout


class RemoteReleaseStateError(ValueError):
    def __init__(self, draft):
        super().__init__('Uzak yayın durumu beklenenle uyuşmuyor')
        self.draft = draft


def verify(data, *, draft, api=gh):
    recheck(data)
    release = json.loads(api('api', f"repos/{data['repository']}/releases/tags/{data['tag']}"))
    if (release.get('tag_name') != data['tag'] or type(release.get('draft')) is not bool
            or release.get('prerelease')):
        raise ValueError('Uzak yayın kimliği veya durumu uyuşmuyor')
    if release['draft'] is not draft:
        raise RemoteReleaseStateError(release['draft'])
    assets = release.get('assets')
    expected = {f['name']: f for f in data['files']}
    if (not isinstance(assets, list) or len(expected) != len(data['files'])
            or any(not isinstance(a, dict) or not isinstance(a.get('name'), str) for a in assets)
            or len(assets) != len(expected) or {a['name'] for a in assets} != set(expected)):
        raise ValueError('Uzak dosya kümesi uyuşmuyor')
    for asset in assets:
        local = expected[asset['name']]
        if asset.get('digest') is not None and asset['digest'] != 'sha256:' + local['sha256']:
            raise ValueError('GitHub dosyası bildirilen SHA-256 ile uyuşmuyor: ' + asset['name'])
        if asset.get('size') is not None and (type(asset['size']) is not int or asset['size'] != local['size']):
            raise ValueError('GitHub dosyası bildirilen boyutla uyuşmuyor: ' + asset['name'])
    with tempfile.TemporaryDirectory(prefix='release-verify-') as temporary:
        # gh release download checks the pinned repository and tag; no external URLs
        # supplied by asset metadata are followed by this module.
        api('release', 'download', data['tag'], '--repo', data['repository'], '--dir', temporary)
        for name, local in expected.items():
            from build_receipt import sha256
            downloaded = Path(temporary) / name
            from path_safety import reject_reparse_path
            reject_reparse_path(downloaded)
            if not downloaded.is_file() or downloaded.stat().st_size != local['size'] or sha256(downloaded) != local['sha256']:
                raise ValueError('GitHub dosyası SHA-256 uyuşmazlığı: ' + name)
    return {'verified': True, 'draft': draft, 'app': data['app'], 'version': data['version'],
            'repository': data['repository'], 'tag': data['tag'], 'release_id': release['id'],
            'release_url': f"https://github.com/{data['repository']}/releases/tag/{data['tag']}",
            'files': {name: f['sha256'] for name, f in expected.items()}}
