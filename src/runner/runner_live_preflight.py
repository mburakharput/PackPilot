"""Read-only GitHub preflight anchored to an exact commit; never dispatches jobs.

Not a security boundary: GitHub branch/workflow permissions must also be enforced.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import base64
import json
import re
import subprocess
from github_sync import REPOSITORIES
from runner_dispatch_preflight import check_dispatch_readiness

SHA = re.compile(r'^[0-9a-fA-F]{40}$')
WORKFLOW = re.compile(r'^[A-Za-z0-9_.-]+\.ya?ml$')


def live_preflight(app, commit_sha, workflow_filename='paketleme-merkezi.yml', *, call=None):
    if app not in REPOSITORIES or not SHA.fullmatch(commit_sha):
        raise ValueError('Uygulama veya commit SHA geçersiz')
    if not WORKFLOW.fullmatch(workflow_filename):
        raise ValueError('Workflow dosya adı geçersiz')
    repo = REPOSITORIES[app]
    call = call or subprocess.run

    def get(endpoint):
        try:
            response = call(['gh', 'api', '--method', 'GET', endpoint],
                            capture_output=True, text=True, timeout=35, check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise RuntimeError('GitHub bağlantısı doğrulanamadı') from None
        if response.returncode:
            raise RuntimeError('GitHub verisi okunamadı veya erişim izni yok')
        try:
            return json.loads(response.stdout)
        except (TypeError, ValueError):
            raise RuntimeError('GitHub yanıtı geçersiz') from None

    info = get(f'repos/{repo}')
    if (info.get('full_name') != repo or info.get('private') is not True
            or (info.get('permissions') or {}).get('admin') is not True):
        raise RuntimeError('Doğru özel depoda yönetici yetkisi gerekli')
    commit = get(f'repos/{repo}/commits/{commit_sha.lower()}')
    if commit.get('sha', '').lower() != commit_sha.lower():
        raise RuntimeError('Git commit eşleşmedi')
    file = get(f'repos/{repo}/contents/.github/workflows/{workflow_filename}?ref={commit_sha.lower()}')
    if file.get('encoding') != 'base64' or not isinstance(file.get('content'), str):
        raise RuntimeError('Workflow içeriği beklenen biçimde değil')
    try:
        raw = base64.b64decode(file['content'], validate=False)
        if len(raw) > 256 * 1024:
            raise ValueError('Workflow fazla büyük')
        workflow = raw.decode('utf-8')
    except (ValueError, UnicodeError):
        raise RuntimeError('Workflow içeriği çözümlenemedi') from None
    available = get(f'repos/{repo}/actions/runners?per_page=100')
    runners = available.get('runners')
    if not isinstance(runners, list):
        raise RuntimeError('Runner listesi geçersiz')
    errors = []
    for runner in runners:
        try:
            if (isinstance(runner, dict) and runner.get('status') == 'online'
                    and runner.get('busy') is False):
                result = check_dispatch_readiness(app, commit_sha=commit_sha,
                          workflow_text=workflow, runner=runner,
                          repo_private=True, repo_admin=True)
                result.update({'workflow_file': workflow_filename,
                               'live_github_checked': True, 'dispatched': False})
                return result
        except ValueError as exc:
            errors.append(str(exc))
    # Validate workflow even if no runner exists, so malformed workflows are rejected.
    from runner_workflow_policy import validate_workflow_text
    validate_workflow_text(workflow)
    raise RuntimeError('Uygun, çevrimiçi ve boşta özel Windows runner bulunamadı')


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--app', required=True, choices=sorted(REPOSITORIES))
    parser.add_argument('--commit', required=True)
    parser.add_argument('--workflow', default='paketleme-merkezi.yml')
    args = parser.parse_args(argv)
    try:
        print(json.dumps(live_preflight(args.app, args.commit, args.workflow), ensure_ascii=False))
        return 0
    except (RuntimeError, ValueError) as exc:
        print(json.dumps({'ready': False, 'error': str(exc)}, ensure_ascii=False))
        return 2

if __name__ == '__main__':
    raise SystemExit(main())
