"""Read-only readiness report for an explicitly reviewed self-hosted workflow.

No runner registration, workflow dispatch, repository writes or publishing.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import subprocess

from github_sync import REPOSITORIES
from runner_status import parse_runners


def workflow_readiness(app, call=subprocess.run):
    if app not in REPOSITORIES:
        raise ValueError('Bilinmeyen uygulama')
    repo = REPOSITORIES[app]
    path = f'repos/{repo}/actions/runners'
    result = call(['gh', 'api', '--method', 'GET', path],
                  capture_output=True, text=True, check=False, timeout=40)
    if result.returncode:
        raise RuntimeError('GitHub runner bilgisi okunamadı; gh yetkisini kontrol edin')
    try:
        runners = parse_runners(json.loads(result.stdout))
    except (ValueError, TypeError) as exc:
        raise RuntimeError('GitHub runner yanıtı geçersiz') from exc
    available = [r['name'] for r in runners if r['online'] and not r['busy']]
    return {'repository': repo, 'available_runner_names': available,
            'runner_ready': bool(available), 'workflow_reviewed': False,
            'can_dispatch': False,
            'note': 'İş akışı dosyası ve runner güvenliği ayrı onaylanmadan başlatma kapalı.'}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--app', required=True, choices=sorted(REPOSITORIES))
    args = parser.parse_args(argv)
    try:
        print(json.dumps(workflow_readiness(args.app), ensure_ascii=False, indent=2))
        return 0
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        print('ÖN KONTROL HATASI: ' + ('GitHub erişimi veya bağlantı hatası' if not isinstance(exc, RuntimeError) else str(exc)))
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
