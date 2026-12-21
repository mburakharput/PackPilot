"""Generate a reviewable build plan from live GitHub checks; never dispatch."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import re
import subprocess
from github_sync import REPOSITORIES
from runner_live_preflight import live_preflight
from runner_job_plan import prepare_build_request

BRANCH = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$')


def build_live_plan(app, branch='main', *, call=None, preflight=None):
    if app not in REPOSITORIES or not isinstance(branch, str) or not BRANCH.fullmatch(branch) or '..' in branch or branch.startswith('refs/') or branch.endswith(('/', '.')) or '@{' in branch:
        raise ValueError('Uygulama veya Git dalı geçersiz')
    call = subprocess.run if call is None else call
    repo = REPOSITORIES[app]
    try:
        result = call(['gh', 'api', '--method', 'GET', f'repos/{repo}/branches/{branch}'], capture_output=True, text=True, timeout=35, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError('GitHub dalı okunamadı') from None
    if result.returncode:
        raise RuntimeError('GitHub dalına erişilemiyor')
    try:
        head = json.loads(result.stdout)['commit']['sha']
    except (ValueError, TypeError, KeyError):
        raise RuntimeError('Geçersiz GitHub dal yanıtı') from None
    if not isinstance(head, str) or not re.fullmatch('[0-9a-fA-F]{40}', head):
        raise RuntimeError('GitHub commit SHA geçersiz')
    checked = preflight(app, head) if preflight is not None else live_preflight(app, head)
    return prepare_build_request(checked, branch=branch, branch_head=head)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--app', required=True, choices=sorted(REPOSITORIES))
    parser.add_argument('--branch', default='main')
    args = parser.parse_args(argv)
    try:
        print(json.dumps(build_live_plan(args.app, args.branch), ensure_ascii=False, indent=2))
        return 0
    except (ValueError, RuntimeError) as exc:
        print(json.dumps({'ready': False, 'error': str(exc)}, ensure_ascii=False))
        return 2

if __name__ == '__main__':
    raise SystemExit(main())
