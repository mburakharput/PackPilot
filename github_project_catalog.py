"""Discover GitHub repositories using the user's existing GitHub CLI login.

No token is stored, printed, or sent to the project registry. Listing is read-only.
"""
import json
import re
import shutil
import subprocess


def available_repositories(*, timeout=35):
    if not shutil.which('gh'):
        raise ValueError('GitHub CLI (gh) bulunamadı. Önce GitHub CLI kurun ve gh auth login ile bağlanın.')
    no_console = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    try:
        subprocess.run(['gh', 'auth', 'status'], capture_output=True, text=True,
                       check=True, timeout=10, creationflags=no_console)
        proc = subprocess.run([
            'gh', 'api', '--paginate', '--slurp',
            'user/repos?affiliation=owner,collaborator,organization_member&per_page=100',
        ], capture_output=True, text=True, check=True, timeout=timeout, creationflags=no_console)
        pages = json.loads(proc.stdout)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError, json.JSONDecodeError) as exc:
        raise ValueError('GitHub depo listesi alınamadı. gh auth status ile oturumu kontrol edin.') from exc
    entries = pages if isinstance(pages, list) else [pages]
    repos = {}
    for page in entries:
        for entry in (page if isinstance(page, list) else []):
            if not isinstance(entry, dict):
                continue
            name = entry.get('full_name', '')
            if isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', name):
                repos[name.casefold()] = {
                    'repository': name, 'name': entry.get('name') or name.split('/')[1],
                    'private': bool(entry.get('private')),
                    'url': entry.get('html_url') or 'https://github.com/' + name,
                }
    return sorted(repos.values(), key=lambda item: item['repository'].casefold())
