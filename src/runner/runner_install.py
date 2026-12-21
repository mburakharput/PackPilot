"""Install a verified Windows runner archive into a new local directory.

Does not register, execute or configure the runner; GUI must request consent.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import os
import shutil
import tempfile
import zipfile
from pathlib import Path

from runner_bundle import RunnerBundleError, verify_runner_bundle


def install_verified_runner(archive, expected_sha256, destination):
    # Refuse existing destinations rather than touching prior runner installations.
    dest = Path(destination).expanduser().absolute()
    if dest.exists() or dest.is_symlink():
        raise RunnerBundleError('Hedef klasör zaten var; üzerine yazma engellendi')
    parent = dest.parent
    if not parent.is_dir() or parent.is_symlink():
        raise RunnerBundleError('Hedef üst klasör mevcut ve güvenli olmalı')
    verified = verify_runner_bundle(archive, expected_sha256)
    staging = Path(tempfile.mkdtemp(prefix='.paketleme-runner-', dir=parent))
    try:
        with zipfile.ZipFile(archive) as z:
            for item in z.infolist():
                if item.is_dir():
                    continue
                target = staging.joinpath(*item.filename.split('/'))
                if not target.resolve().is_relative_to(staging.resolve()):
                    raise RunnerBundleError('Güvensiz dosya hedefi')
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(item) as src, target.open('xb') as dst:
                    shutil.copyfileobj(src, dst, length=1024 * 1024)
        if not all((staging / x).is_file() for x in ('config.cmd', 'run.cmd')):
            raise RunnerBundleError('Runner çalıştırma dosyaları eksik')
        # Atomic on the same volume; never overwrite another directory.
        if dest.exists() or dest.is_symlink():
            raise RunnerBundleError('Hedef kurulum sırasında oluşturuldu')
        staging.rename(dest)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    return {'installed_files': True, 'directory': str(dest),
            'sha256': verified['sha256'], 'registered': False,
            'executed': False, 'workflow_dispatched': False}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('--zip', required=True)
    p.add_argument('--sha256', required=True)
    p.add_argument('--destination', required=True)
    args = p.parse_args(argv)
    try:
        result = install_verified_runner(args.zip, args.sha256, args.destination)
    except (OSError, RunnerBundleError, zipfile.BadZipFile) as error:
        print(json.dumps({'ok': False, 'error': str(error)}, ensure_ascii=False))
        return 2
    print(json.dumps({'ok': True, **result}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
