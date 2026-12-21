"""Prepare an immutable, read-only build request for explicit user approval.

This module NEVER calls workflow_dispatch. Workflow dispatch takes a branch/tag
ref (not a commit SHA); the head must match the reviewed commit at approval time.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import re
from pathlib import Path

from github_sync import REPOSITORIES

_SHA = re.compile(r'^[0-9a-fA-F]{40}$')
_REF = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._/-]{0,199}$')
_WORKFLOW = re.compile(r'^[A-Za-z0-9_.-]+\.ya?ml$')


def prepare_build_request(preflight, *, branch, branch_head, workflow='paketleme-merkezi.yml'):
    if not isinstance(preflight, dict) or preflight.get('live_github_checked') is not True:
        raise ValueError('Canlı GitHub ön kontrolü gerekli')
    app = next((name for name, repo in REPOSITORIES.items()
                if repo == preflight.get('repository')), None)
    if app is None or preflight.get('ready_for_manual_dispatch') is not True:
        raise ValueError('Geçersiz veya başarısız ön kontrol')
    sha = preflight.get('commit_sha')
    if not isinstance(sha, str) or not _SHA.fullmatch(sha):
        raise ValueError('Geçersiz commit')
    if not isinstance(branch_head, str) or not _SHA.fullmatch(branch_head):
        raise ValueError('Geçersiz dal SHA')
    if sha.lower() != branch_head.lower():
        raise ValueError('Dal değişmiş; GitHub kontrolü yeniden yapılmalı')
    if (not isinstance(branch, str) or not _REF.fullmatch(branch)
            or branch.startswith(('/', '-')) or '..' in branch or '// ' in branch
            or branch.endswith(('/', '.')) or '@{' in branch
            or branch.startswith('refs/') or branch in ('.', '..')):
        raise ValueError('Geçersiz Git dalı')
    if (not _WORKFLOW.fullmatch(workflow)
            or workflow != preflight.get('workflow_file')):
        raise ValueError('Ön kontrolden farklı workflow dosyası')
    return {
        'app': app,
        'repository': REPOSITORIES[app],
        'workflow': workflow,
        'ref': branch,
        'reviewed_commit': sha.lower(),
        'runner_id': preflight.get('runner_id'),
        'inputs': {'expected_commit': sha.lower(), 'publish': 'false'},
        'requires_explicit_dispatch_approval': True,
        'requires_head_recheck_at_dispatch': True,
        'dispatched': False,
        'published': False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description='Yalnızca iş planı hazırlar; Actions başlatmaz.')
    parser.add_argument('--preflight-json', required=True, type=Path)
    parser.add_argument('--branch', required=True)
    parser.add_argument('--branch-head', required=True)
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.preflight_json.read_text(encoding='utf-8'))
        result = prepare_build_request(data, branch=args.branch, branch_head=args.branch_head)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError, TypeError) as exc:
        print(json.dumps({'ready': False, 'error': str(exc)}, ensure_ascii=False))
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
