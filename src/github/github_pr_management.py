"""Explicit, fail-closed management of source PRs. Never publishes a Release.

Remote writes require a selected exact PR number, repository, head commit and
an explicit UI confirmation. All mutating operations re-read GitHub state.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import re
import subprocess

from github_sync import repositories
from github_pr_gate import read_pr
from pr_tracking import owns_pr_head

SHA = re.compile(r'^[0-9a-fA-F]{40}$')
BRANCH = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._/-]{0,180}$')


def _cli(args, *, runner=subprocess.run, timeout=60):
    result = runner(args, capture_output=True, text=True, encoding='utf-8',
                    errors='replace', timeout=timeout,
                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if result.returncode:
        # CLI stderr can contain credential-bearing repository URLs.
        raise RuntimeError('GitHub işlemi başarısız oldu; bağlantı ve izinleri kontrol edin.')
    return result.stdout.strip()


def _repo(app):
    repo = repositories().get(app)
    if not repo or not re.fullmatch(r'[\w.-]+/[\w.-]+', repo):
        raise ValueError('Seçilen uygulamanın doğrulanmış GitHub deposu yok.')
    return repo


def list_source_prs(app, *, runner=subprocess.run):
    """Read open and closed PRs for one configured repository, without mutation."""
    repo = _repo(app)
    raw = _cli(['gh', 'pr', 'list', '--repo', repo, '--state', 'all', '--limit', '50',
                '--json', 'number,title,url,state,isDraft,headRefOid,headRefName,baseRefName,mergedAt'],
               runner=runner)
    items = json.loads(raw)
    if not isinstance(items, list):
        raise RuntimeError('GitHub PR listesi beklenen biçimde değil.')
    valid = []
    for item in items:
        if (isinstance(item, dict) and type(item.get('number')) is int and item['number'] > 0
                and item.get('baseRefName') == 'main'
                and item.get('state') in ('OPEN', 'CLOSED', 'MERGED')):
            valid.append({k: item.get(k) for k in ('number', 'title', 'url', 'state',
                 'isDraft', 'headRefOid', 'headRefName', 'baseRefName', 'mergedAt')})
    return valid


def _fresh(app, number, repo, sha, *, reader=read_pr):
    if not SHA.fullmatch(str(sha)):
        raise ValueError('Onaylanan PR commit SHA geçersiz.')
    if repo != _repo(app):
        raise ValueError('Onaylanan hedef GitHub deposu değişti.')
    actual, data, ready, reasons = reader(app, number)
    if actual.casefold() != repo.casefold() or data.get('headRefOid') != sha:
        raise RuntimeError('PR/depo/commit değişti; yeniden inceleyip onaylayın.')
    if data.get('baseRefName') != 'main':
        raise RuntimeError('PR main dalını hedeflemiyor.')
    return data, ready, reasons


def manage_pr(app, number, repo, sha, action, *, reader=read_pr,
              runner=subprocess.run, expected_branch=None):
    if type(number) is not int or number <= 0:
        raise ValueError('PR numarası geçersiz.')
    if action not in ('ready', 'close', 'delete-branch'):
        raise ValueError('İzin verilmeyen PR işlemi.')
    print('[1/4] Uygulama ve GitHub deposu doğrulanıyor', flush=True)
    data, ready, reasons = _fresh(app, number, repo, sha, reader=reader)
    print('[2/4] PR hedef dalı ve commit tekrar doğrulandı', flush=True)
    branch = data.get('headRefName', '')
    if action == 'ready':
        if data.get('state') != 'OPEN' or data.get('isDraft') is not True:
            raise RuntimeError('Yalnız açık taslak PR incelemeye hazır yapılabilir.')
        args = ['gh', 'pr', 'ready', str(number), '--repo', repo]
    elif action == 'close':
        if data.get('state') != 'OPEN':
            raise RuntimeError('Yalnız açık PR kapatılabilir.')
        args = ['gh', 'pr', 'close', str(number), '--repo', repo]
    else:
        if data.get('state') not in ('CLOSED', 'MERGED'):
            raise RuntimeError('Kaynak dalı yalnız kapatılmış/birleştirilmiş PR için silinebilir.')
        if (not expected_branch or branch != expected_branch or not BRANCH.fullmatch(branch)
                or '..' in branch or branch.endswith('/') or branch.endswith('.lock')
                or branch in ('main', 'master') or not branch.startswith('paketleme/yerel-kaynak-')):
            raise RuntimeError('Kaynak dalı güvenli PackPilot PR dalı değil.')
        if not owns_pr_head(app, repo, number, branch, sha):
            raise RuntimeError('Dalın PackPilot tarafından oluşturulduğuna ait yerel kayıt doğrulanamadı.')
        # Never delete an arbitrary fork's branch via origin.
        info = json.loads(_cli(['gh', 'pr', 'view', str(number), '--repo', repo,
                       '--json', 'headRepositoryOwner,headRepository'], runner=runner))
        owner = info.get('headRepositoryOwner') or {}
        head_repo = info.get('headRepository') or {}
        if (not isinstance(owner, dict) or not isinstance(head_repo, dict)
                or f"{owner.get('login', '')}/{head_repo.get('name', '')}".casefold() != repo.casefold()):
            raise RuntimeError('PR kaynak dalı kayıtlı hedef depoya ait değil.')
        ref = 'refs/heads/' + branch
        args = ['git', 'push', f'--force-with-lease={ref}:{sha}',
                f'https://github.com/{repo}.git', ':' + ref]
    print('[3/4] Ayrı onaylanan GitHub PR işlemi yürütülüyor', flush=True)
    _cli(args, runner=runner, timeout=90)
    print('[4/4] GitHub işlem komutu başarıyla tamamlandı', flush=True)
    print(f'PR_İŞLEM_SONUCU={action} #{number} {repo}', flush=True)
    return True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--app', required=True)
    parser.add_argument('--pr', type=int, required=True)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--expected-sha', required=True)
    parser.add_argument('--action', choices=('ready', 'close', 'delete-branch'), required=True)
    parser.add_argument('--expected-branch')
    args = parser.parse_args()
    try:
        manage_pr(args.app, args.pr, args.repo, args.expected_sha, args.action,
                  expected_branch=args.expected_branch)
    except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
        parser.exit(2, 'PR işlemi engellendi veya başarısız oldu. PR durumunu yenileyin.\n')


if __name__ == '__main__':
    main()
