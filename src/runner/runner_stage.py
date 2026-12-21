"""Safely inspect an already SHA-256-verified runner ZIP in temporary storage.

This performs no runner registration, execution, or persistent installation.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import os
import tempfile
import zipfile
from pathlib import Path
from runner_bundle import verify_runner_bundle, RunnerBundleError


def inspect_runner_staging(archive, expected_sha256):
    # Verify before reading members or writing any extracted bytes.
    result = verify_runner_bundle(archive, expected_sha256)
    with tempfile.TemporaryDirectory(prefix='paketleme-runner-check-') as scratch:
        base = Path(scratch).resolve()
        with zipfile.ZipFile(archive) as z:
            for member in z.infolist():
                # ZIP paths have already passed bundle path and size limits.
                if member.is_dir():
                    continue
                dest = (base / member.filename).resolve()
                if not dest.is_relative_to(base):
                    raise RunnerBundleError('Geçici klasör dışına yazma engellendi')
                dest.parent.mkdir(parents=True, exist_ok=True)
                # Exclusive creation; never overwrite an extracted file.
                with z.open(member) as source, dest.open('xb') as target:
                    remaining = member.file_size
                    while remaining:
                        chunk = source.read(min(1024 * 1024, remaining))
                        if not chunk:
                            raise RunnerBundleError('Arşiv dosyası eksik okundu')
                        target.write(chunk)
                        remaining -= len(chunk)
            for item in ('config.cmd', 'run.cmd'):
                if not (base / item).is_file():
                    raise RunnerBundleError('Runner bileşeni açılmadı: ' + item)
    return {**result, 'temporary_files_cleaned': True,
            'installed': False, 'registered': False}


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('--zip', required=True)
    p.add_argument('--sha256', required=True)
    args = p.parse_args(argv)
    try:
        result = inspect_runner_staging(args.zip, args.sha256)
    except (OSError, RunnerBundleError, zipfile.BadZipFile, RuntimeError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps({'ok': True, **result}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
