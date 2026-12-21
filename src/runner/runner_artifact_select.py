"""Select an unexpired artifact from the newest successful manual run.

Read-only metadata selection; no workflows are dispatched and nothing published.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import re
from runner_monitor import inspect_runs
from github_sync import REPOSITORIES

HEX40 = re.compile(r'^[0-9a-fA-F]{40}$')


def select_candidate(app, *, commit=None, call=None):
    if app not in REPOSITORIES:
        raise ValueError('Bilinmeyen uygulama')
    if commit is not None and not HEX40.fullmatch(commit):
        raise ValueError('Geçersiz commit')
    result = inspect_runs(app, commit=commit, call=call, limit=30)
    for run in result['runs']:
        if run['status'] != 'completed' or run['conclusion'] != 'success':
            continue
        artifacts = [a for a in run.get('artifacts', []) if
                     type(a.get('id')) is int and a['id'] > 0 and
                     isinstance(a.get('name'), str) and a['name'].strip() and
                     a.get('expired') is False and
                     type(a.get('size_in_bytes')) is int and a['size_in_bytes'] > 0]
        if not artifacts:
            continue
        # Do not arbitrarily sign/download an artifact when the run has multiple
        # candidates. A human must choose the intended artifact in that case.
        if len(artifacts) != 1:
            raise ValueError('Birden fazla artifact var; otomatik seçim güvenli değil')
        a = artifacts[0]
        return {'app':app, 'repository':result['repository'], 'run_id':run['id'],
                'artifact_id':a['id'], 'artifact_name':a['name'],
                'commit':run['commit'], 'size_in_bytes':a['size_in_bytes'],
                'selected_automatically':True, 'signed':False, 'published':False}
    raise ValueError('Başarılı manuel işleme ait uygun artifact bulunamadı')


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--app', required=True, choices=sorted(REPOSITORIES))
    parser.add_argument('--commit')
    args = parser.parse_args(argv)
    try:
        print(json.dumps(select_candidate(args.app, commit=args.commit), ensure_ascii=False))
        return 0
    except (ValueError, RuntimeError) as exc:
        print(json.dumps({'error':str(exc)}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
