"""Read-only GitHub Actions status and artifact metadata; no dispatch/download."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import re
import subprocess
from github_sync import REPOSITORIES

SHA = re.compile(r'^[0-9a-fA-F]{40}$')


def inspect_runs(app, *, commit=None, call=None, limit=10):
    if app not in REPOSITORIES:
        raise ValueError('Bilinmeyen uygulama')
    if commit is not None and (not isinstance(commit, str) or not SHA.fullmatch(commit)):
        raise ValueError('Geçersiz commit SHA')
    if not isinstance(limit, int) or not 1 <= limit <= 30:
        raise ValueError('Geçersiz sonuç sınırı')
    repo = REPOSITORIES[app]
    call = call or subprocess.run

    def get(path):
        try:
            proc = call(['gh', 'api', '--method', 'GET', path], capture_output=True,
                        text=True, timeout=40, check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise RuntimeError('GitHub durum sorgusu yapılamadı') from None
        if proc.returncode != 0:
            raise RuntimeError('GitHub durum verisine erişilemiyor')
        try:
            obj = json.loads(proc.stdout)
        except (TypeError, ValueError):
            raise RuntimeError('GitHub yanıtı geçersiz') from None
        if not isinstance(obj, dict):
            raise RuntimeError('GitHub yanıtı geçersiz')
        return obj

    suffix = f'&head_sha={commit.lower()}' if commit else ''
    data = get(f'repos/{repo}/actions/runs?per_page={limit}&event=workflow_dispatch{suffix}')
    runs = data.get('workflow_runs')
    if not isinstance(runs, list):
        raise RuntimeError('GitHub iş listesi geçersiz')
    output = []
    for item in runs[:limit]:
        if not isinstance(item, dict):
            continue
        run_id, sha = item.get('id'), item.get('head_sha')
        if not isinstance(run_id, int) or isinstance(run_id, bool) or run_id <= 0:
            continue
        if not isinstance(sha, str) or not SHA.fullmatch(sha):
            continue
        if commit and sha.lower() != commit.lower():
            continue
        if item.get('event') != 'workflow_dispatch':
            continue
        record = {'id': run_id, 'commit': sha.lower(), 'status': item.get('status'),
                  'conclusion': item.get('conclusion'), 'html_url': item.get('html_url')}
        if item.get('status') == 'completed' and item.get('conclusion') == 'success':
            artifacts = get(f'repos/{repo}/actions/runs/{run_id}/artifacts?per_page=100').get('artifacts')
            if not isinstance(artifacts, list):
                raise RuntimeError('GitHub artifact listesi geçersiz')
            record['artifacts'] = [
                {'name': a.get('name'), 'size_in_bytes': a.get('size_in_bytes'),
                 'expired': a.get('expired'), 'id': a.get('id')}
                for a in artifacts if isinstance(a, dict) and a.get('expired') is False
            ]
            record['verified'] = False  # Artifact metadata is never cryptographic proof.
        output.append(record)
    return {'repository': repo, 'read_only': True, 'runs': output, 'downloaded': False,
            'dispatched': False, 'published': False}


def main(argv=None):
    parser = argparse.ArgumentParser(description='GitHub Actions durumunu salt okunur sorgular.')
    parser.add_argument('--app', required=True, choices=sorted(REPOSITORIES))
    parser.add_argument('--commit')
    args = parser.parse_args(argv)
    try:
        print(json.dumps(inspect_runs(args.app, commit=args.commit), ensure_ascii=False, indent=2))
        return 0
    except (ValueError, RuntimeError) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
