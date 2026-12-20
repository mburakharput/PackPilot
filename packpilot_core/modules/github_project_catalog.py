"""Read-only GitHub repository catalog through the existing gh CLI session.

Authentication, enumeration and network failures are intentionally distinct.
No credentials are stored or included in error messages.
"""
import json
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import re
import shutil
import subprocess
import sys


def _invoke(gh, arguments, *, timeout):
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    try:
        return subprocess.run([gh, *arguments], capture_output=True, text=True,
                              encoding='utf-8', errors='strict', check=False,
                              timeout=timeout, creationflags=flags)
    except subprocess.TimeoutExpired as exc:
        raise ValueError('GitHub isteği zaman aşımına uğradı. İnternet bağlantısını kontrol edip yeniden deneyin.') from exc
    except (OSError, UnicodeError, subprocess.CalledProcessError) as exc:
        raise ValueError('GitHub CLI çalıştırılamadı veya yanıt okunamadı.') from exc


def _api_failure(result, *, purpose):
    """Translate gh errors without leaking command output or authentication tokens."""
    output = (getattr(result, 'stderr', '') or '').lower()
    if any(part in output for part in ('401', 'bad credentials', 'authentication required', 'not logged in')):
        return ValueError('GitHub oturumu geçersiz. Ayarlar bölümünden bağlantıyı yeniden doğrulayın.')
    if any(part in output for part in ('403', 'resource not accessible', 'insufficient', 'permission denied')):
        return ValueError('GitHub hesabı doğrulandı ancak depo listesine erişim yetkisi reddedildi.')
    if any(part in output for part in ('rate limit', 'secondary rate limit')):
        return ValueError('GitHub API istek sınırına ulaşıldı. Daha sonra yeniden deneyin.')
    if any(part in output for part in ('timed out', 'could not resolve', 'connection refused', 'network', 'tls')):
        return ValueError('GitHub ağ bağlantısı kurulamadı. İnternet veya proxy ayarlarını kontrol edin.')
    return ValueError(f'GitHub {purpose} isteği başarısız oldu (çıkış kodu: {result.returncode}).')


def available_repositories(*, timeout=35, inspect_extensions=False):
    gh = shutil.which('gh')
    if not gh:
        raise ValueError('GitHub CLI (gh) bulunamadı. Gerekli Araçlar bölümünden kurun.')
    # The account indicator uses this same check. Avoid a second, stricter
    # `gh auth status` probe, which can fail for unrelated hosts/accounts.
    user = _invoke(gh, ['api', 'user', '--jq', '.login'], timeout=min(15, timeout))
    if getattr(user, 'returncode', 0):
        raise _api_failure(user, purpose='hesap doğrulama')
    login = (user.stdout or '').strip()
    if not re.fullmatch(r'[A-Za-z0-9-]{1,39}', login):
        raise ValueError('GitHub hesap kimliği doğrulanamadı.')

    result = _invoke(gh, ['api', '--paginate', '--slurp',
                           'user/repos?affiliation=owner,collaborator,organization_member&per_page=100'],
                     timeout=timeout)
    if getattr(result, 'returncode', 0):
        raise _api_failure(result, purpose='depo listeleme')
    if not isinstance(result.stdout, str) or not result.stdout.strip():
        raise ValueError('GitHub depo listeleme yanıtı boş; bağlantı doğrulaması başarılı.')
    try:
        pages = json.loads(result.stdout)
    except (ValueError, TypeError) as exc:
        raise ValueError('GitHub depo listeleme yanıtı geçersiz JSON içeriyor.') from exc
    if not isinstance(pages, list):
        raise ValueError('GitHub depo listeleme yanıtı beklenen biçimde değil.')

    repos = {}
    for page in pages:
        for entry in (page if isinstance(page, list) else []):
            if not isinstance(entry, dict):
                continue
            name = entry.get('full_name', '')
            if isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', name):
                repos[name.casefold()] = {
                    'repository': name, 'repository_id': entry.get('id') if type(entry.get('id')) is int and entry['id'] > 0 else None, 'name': entry.get('name') or name.split('/')[1],
                    'private': entry.get('private') is True,
                    'owned': name.split('/')[0].casefold() == login.casefold(),
                    'url': entry.get('html_url') or 'https://github.com/' + name,
                    'description': entry.get('description') if isinstance(entry.get('description'), str) else '',
                    'topics': [v for v in entry.get('topics', []) if isinstance(v, str)][:30]
                              if isinstance(entry.get('topics'), list) else [],
                }
    rows = sorted(repos.values(), key=lambda item: item['repository'].casefold())
    return enrich_extension_metadata(rows, gh=gh) if inspect_extensions else rows


def _root_browser_manifest(gh, repository, *, timeout=5):
    """A bounded read-only manifest check. Never infer a build target from a repo name.

    Only root manifest.json identifies an extension *repository*. A desktop app
    with extension/manifest.json remains a desktop app.
    """
    if not isinstance(repository, str) or not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository):
        return False
    try:
        response = _invoke(gh, ['api', f'repos/{repository}/contents/manifest.json'], timeout=timeout)
        if response.returncode or not isinstance(response.stdout, str) or len(response.stdout) > 120_000:
            return False
        blob = json.loads(response.stdout)
        if not isinstance(blob, dict) or blob.get('type') != 'file' or blob.get('encoding') != 'base64':
            return False
        encoded = blob.get('content')
        if not isinstance(encoded, str) or len(encoded) > 100_000:
            return False
        raw = base64.b64decode(encoded, validate=False)
        if len(raw) > 48_000:
            return False
        manifest = json.loads(raw.decode('utf-8'))
        return (isinstance(manifest, dict) and type(manifest.get('manifest_version')) is int
                and manifest['manifest_version'] in (2, 3)
                and isinstance(manifest.get('name'), str) and bool(manifest['name'].strip())
                and isinstance(manifest.get('version'), str) and bool(manifest['version'].strip()))
    except (ValueError, OSError, UnicodeError, TypeError, base64.binascii.Error):
        return False


def enrich_extension_metadata(rows, *, gh=None, max_probes=36):
    """Best-effort source-backed classification on a non-UI discovery thread.

    Probe only authenticated user's repositories; access failures never overwrite
    existing manual categories or turn a Windows program into an extension.
    """
    if not isinstance(rows, list):
        return rows
    from github_application_registry import discovered_kind
    if gh is None:
        gh = shutil.which('gh')
    if not gh:
        return rows
    candidates = [row for row in rows if isinstance(row, dict) and row.get('owned') is True
                  and discovered_kind(row) is None and isinstance(row.get('repository'), str)]
    if not candidates or max_probes < 1:
        return rows
    targets = candidates[:max_probes]
    # 6 independent requests, each capped at 5s. This work runs outside Qt UI.
    with ThreadPoolExecutor(max_workers=6, thread_name_prefix='packpilot-extension-probe') as pool:
        futures = {pool.submit(_root_browser_manifest, gh, row['repository']): row for row in targets}
        for future in as_completed(futures):
            try:
                if future.result():
                    futures[future]['source_kind'] = 'extension'
            except Exception:
                pass  # Catalog discovery is best-effort, not a release gate.
    return rows
