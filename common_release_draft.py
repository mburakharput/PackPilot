"""Explicit draft preparation; never publish, overwrite or target source repos."""
import json
import re
import subprocess
import tempfile
from pathlib import Path
from common_release import recheck
from common_release_signature_review import review
from release_remote_integrity import gh, verify
from build_receipt import sha256
from release_version_guard import require_plan_newer
from release_repository_check import require_public_target


def _read_remote_object(api, endpoint):
    try:
        response = api('api', endpoint)
    except subprocess.CalledProcessError as exc:
        details = f'{exc.stdout or ""}\n{exc.stderr or ""}'
        if re.search(r'\bHTTP\s+404\b|\b404\s+Not Found\b', details, re.IGNORECASE):
            return None
        raise ValueError('GitHub tag/yayın durumu doğrulanamadı; işlem durduruldu') from exc
    try:
        value = json.loads(response)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError('GitHub tag/yayın yanıtı okunamadı; işlem durduruldu') from exc
    if not isinstance(value, dict):
        raise ValueError('GitHub tag/yayın yanıtı geçersiz; işlem durduruldu')
    return value


def _missing_assets(data, release, api):
    expected = {item['name']: item for item in data['files']}
    assets = release.get('assets', [])
    if not isinstance(assets, list):
        raise ValueError('GitHub taslak dosya listesi geçersiz; işlem durduruldu')
    names = [item.get('name') for item in assets if isinstance(item, dict)]
    if len(names) != len(assets) or any(not isinstance(name, str) for name in names):
        raise ValueError('GitHub taslak dosya listesi geçersiz; işlem durduruldu')
    if len(names) != len(set(names)) or set(names) - set(expected):
        raise ValueError('GitHub taslak beklenmeyen veya yinelenen dosya içeriyor; üzerine yazma engellendi')
    if names:
        with tempfile.TemporaryDirectory(prefix='release-draft-resume-') as temporary:
            api('release', 'download', data['tag'], '--repo', data['repository'], '--dir', temporary)
            for name in names:
                downloaded = Path(temporary) / name
                from path_safety import reject_reparse_path
                reject_reparse_path(downloaded)
                if (not downloaded.is_file() or downloaded.stat().st_size != expected[name]['size']
                        or sha256(downloaded) != expected[name]['sha256']):
                    raise ValueError('Mevcut GitHub taslak dosyası planla uyuşmuyor: ' + name)
    return [item for item in data['files'] if item['name'] not in set(names)]


def _verify_draft_owner(release, api):
    author = release.get('author')
    if not isinstance(author, dict) or not isinstance(author.get('login'), str):
        raise ValueError('Mevcut GitHub taslağının sahibi doğrulanamadı')
    try:
        account = json.loads(api('api', 'user'))
    except (TypeError, json.JSONDecodeError, subprocess.CalledProcessError) as exc:
        raise ValueError('GitHub hesabı taslak sahipliği için doğrulanamadı') from exc
    if not isinstance(account, dict) or account.get('login') != author['login']:
        raise ValueError('Mevcut GitHub taslağı bu oturumun hesabına ait değil')


def create(data, trusted_public_key=None, *, authorized=False, notes=None, api=gh):
    if not authorized:
        raise ValueError('GitHub taslak oluşturma yetkisi gerekli')
    recheck(data)
    review(data, trusted_public_key)
    local_source = data.get('source_kind') == 'local-snapshot'
    if local_source:
        from source_provenance import describe
        source = describe(data['receipt'])
        if source['kind'] != 'local-snapshot' or source['sha256'] != data.get('source_sha256'):
            raise ValueError('Taslak için imzalı yerel kaynak özeti gerekli')
    elif not isinstance(data.get('source_commit'), str) or not re.fullmatch(r'[0-9a-f]{40}', data['source_commit']):
        raise ValueError('Taslak için doğrulanmış kaynak commit kaydı gerekli')
    if data['receipt']['kind'] == 'extension':
        raise ValueError('Eklenti paketi tarayıcı mağazasına hazırlanmalı')
    return _upload_verified_plan(data, notes=notes, api=api)


def _upload_verified_plan(data, *, notes, api, before_verify=None):
    """Upload a locally checked plan without overwriting a release or asset."""
    local_source = data.get('source_kind') == 'local-snapshot'
    require_public_target(data, api=api)

    release_endpoint = f"repos/{data['repository']}/releases/tags/{data['tag']}"
    existing_release = _read_remote_object(api, release_endpoint)
    if existing_release is not None:
        if (existing_release.get('tag_name') != data['tag']
                or existing_release.get('draft') is not True
                or existing_release.get('prerelease') is True):
            raise ValueError('Aynı GitHub etiketi taslak olmayan bir yayında kullanılıyor; üzerine yazma engellendi')
        _verify_draft_owner(existing_release, api)
        require_plan_newer(data, api=api)
        missing = _missing_assets(data, existing_release, api)
        if missing:
            require_public_target(data, api=api)
            api('release', 'upload', data['tag'], '--repo', data['repository'],
                *[item['path'] for item in missing])
        if before_verify:
            before_verify()
        return verify(data, draft=True, api=api)

    tag_endpoint = f"repos/{data['repository']}/git/ref/tags/{data['tag']}"
    if _read_remote_object(api, tag_endpoint) is not None:
        raise ValueError('GitHub etiketi zaten var; yeni sürüm etiketi kullanılmalı')
    require_plan_newer(data, api=api)

    if notes is None:
        notes = (('Paketleme Merkezi yerel kaynak adayı\nYerel kaynak SHA-256: '
                  + data['source_sha256'] + '\nGitHub kaynak commit doğrulaması iddia edilmez.')
                 if local_source else 'Paketleme Merkezi doğrulanmış yayın adayı\nSource: '
                 + data['source_repository'] + '@' + data['source_commit'])
    if not isinstance(notes, str) or not notes.strip() or len(notes) > 60000:
        raise ValueError('Sürüm notları boş veya izin verilen uzunluktan fazla')
    require_public_target(data, api=api)
    api('release', 'create', data['tag'], '--repo', data['repository'], '--draft', '--title', data['tag'], '--notes', notes)
    require_public_target(data, api=api)
    api('release', 'upload', data['tag'], '--repo', data['repository'], *[f['path'] for f in data['files']])
    if before_verify:
        before_verify()
    return verify(data, draft=True, api=api)
