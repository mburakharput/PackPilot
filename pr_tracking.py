"""Remember only public PR identifiers, never credentials or source contents."""
import json
import os
import re
from pathlib import Path


def tracking_path():
    base = Path(os.environ.get('LOCALAPPDATA') or (Path.home() / '.local' / 'share'))
    return base / 'PaketlemeMerkezi' / 'recent-prs.json'


def parse_pr_url(url, expected_repository):
    match = re.fullmatch(r'https://github\.com/([\w.-]+/[\w.-]+)/pull/([1-9][0-9]*)/?', url.strip())
    if not match or match.group(1).casefold() != expected_repository.casefold():
        raise ValueError('PR adresi beklenen GitHub deposuna ait değil')
    return int(match.group(2))


def save_pr(app, repo, url, *, destination=None, owned_head=None):
    number = parse_pr_url(url, repo)
    path = Path(destination) if destination is not None else tracking_path()
    data = {}
    if path.is_file():
        try:
            value = json.loads(path.read_text(encoding='utf-8'))
            if isinstance(value, dict):
                data = value
        except (ValueError, OSError):
            pass
    data[app] = {'repo': repo, 'number': number, 'url': url.strip()}
    if owned_head is not None:
        branch, sha = owned_head
        if not (branch.startswith('paketleme/yerel-kaynak-') and re.fullmatch(r'[0-9a-f]{40}', sha)):
            raise ValueError('PackPilot PR dal kaydı geçersiz.')
        data.setdefault('_owned_heads', {})[f'{repo.casefold()}#{number}'] = {
            'app': app, 'branch': branch, 'sha': sha,
        }
    from recovery_storage import write
    write(path, data)
    return number


def owns_pr_head(app, repo, number, branch, sha, *, destination=None):
    path = Path(destination) if destination is not None else tracking_path()
    try:
        item = json.loads(path.read_text(encoding='utf-8'))['_owned_heads'][f'{repo.casefold()}#{number}']
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return item == {'app': app, 'branch': branch, 'sha': sha}


def recent_pr(app, repo, *, destination=None):
    path = Path(destination) if destination is not None else tracking_path()
    try:
        item = json.loads(path.read_text(encoding='utf-8')).get(app, {})
        number = item.get('number')
        if item.get('repo', '').casefold() == repo.casefold() and type(number) is int and number > 0:
            return number
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    return None
