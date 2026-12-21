"""Read-only runner registration readiness; never registers or dispatches."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import platform
import re
import subprocess
from pathlib import Path
from github_sync import REPOSITORIES


def registration_readiness(app, directory, *, system=None, machine=None, command=None):
    if app not in REPOSITORIES:
        raise ValueError('Bilinmeyen uygulama')
    repository = REPOSITORIES[app]
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository):
        raise ValueError('Geçersiz depo')
    system = platform.system() if system is None else system
    machine = platform.machine() if machine is None else machine
    if system.lower() != 'windows' or machine.lower() not in ('amd64', 'x86_64'):
        raise RuntimeError('Windows x64 gerekli')
    from path_safety import resolve_existing
    folder = resolve_existing(directory)
    if not folder.is_dir() or not all((folder / name).is_file() for name in ('config.cmd', 'run.cmd')):
        raise RuntimeError('Runner dosyaları eksik')
    if any((folder / name).exists() for name in ('.runner', '.credentials')):
        raise RuntimeError('Runner zaten kayıtlı; üzerine yazılamaz')
    command = command or subprocess.run
    try:
        response = command(['gh', 'auth', 'status'], capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError('GitHub oturumu denetlenemedi') from None
    if response.returncode:
        raise RuntimeError('GitHub giriş yetkisi bulunamadı')
    try:
        details = command(['gh', 'api', f'repos/{repository}', '--jq',
                           '{private: .private, admin: .permissions.admin, full_name: .full_name}'],
                          capture_output=True, text=True, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError('Depo yetkileri denetlenemedi') from None
    if details.returncode:
        raise RuntimeError('Özel depoya erişim veya yetki bulunamadı')
    try:
        info = json.loads(details.stdout)
    except (ValueError, TypeError):
        raise RuntimeError('Depo yetki yanıtı geçersiz') from None
    if (info.get('full_name') != repository or info.get('private') is not True
            or info.get('admin') is not True):
        raise RuntimeError('Runner kaydı için doğru özel depoda yönetici izni gerekli')
    return {'ready': True, 'app': app, 'repository': repository,
            'runner_directory': str(folder),
            'registration_url': f'https://github.com/{repository}/settings/actions/runners/new',
            'registered': False, 'registration_started': False, 'workflow_dispatched': False}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--app', required=True, choices=sorted(REPOSITORIES))
    parser.add_argument('--directory', required=True)
    args = parser.parse_args(argv)
    try:
        result = registration_readiness(args.app, args.directory)
    except (ValueError, RuntimeError, OSError) as exc:
        print(json.dumps({'ready': False, 'error': str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
