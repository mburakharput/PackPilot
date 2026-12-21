"""Non-mutating readiness checks before any self-hosted runner setup.

Does not fetch registration tokens, register a runner, or start workflows.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import platform
import shutil
import subprocess

from github_sync import REPOSITORIES


def check_runner_prerequisites(app, which=shutil.which, execute=subprocess.run,
                               system=platform.system, machine=platform.machine):
    if app not in REPOSITORIES:
        raise ValueError('Bilinmeyen uygulama')
    checks = {
        'windows': system().lower() == 'windows',
        'x64': machine().lower() in ('amd64', 'x86_64'),
        'git': bool(which('git')),
        'gh': bool(which('gh')),
        'powershell': bool(which('pwsh') or which('powershell')),
    }
    if checks['gh']:
        try:
            result = execute(['gh', 'auth', 'status'], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, check=False, timeout=15)
            checks['github_authenticated'] = result.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            checks['github_authenticated'] = False
    else:
        checks['github_authenticated'] = False
    return {'repository': REPOSITORIES[app], 'checks': checks,
            'ready_for_manual_registration': all(checks.values()),
            'next_step': 'Runner kaydı ayrı açık onay ve GitHub kayıt yetkisi gerektirir.'}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--app', required=True, choices=sorted(REPOSITORIES))
    args = parser.parse_args(argv)
    report = check_runner_prerequisites(args.app)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report['ready_for_manual_registration'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
