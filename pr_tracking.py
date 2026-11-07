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


def save_pr(app, repo, url, *, destination=None):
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
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
    os.replace(temporary, path)
    return number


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
