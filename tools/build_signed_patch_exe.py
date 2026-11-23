"""Windows-only CLI for Authenticode + Ed25519 signed, verification-only patch EXE.

Run after the signed delta is produced; this tool NEVER uploads/publishes.
The patch EXE's installation entry point remains disabled pending Windows E2E.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from delivery_patch_exe_builder import build_signed_patch_exe


def main(argv=None):
    p = argparse.ArgumentParser(description='İmzalı, doğrulama amaçlı Windows Yama EXE üret')
    for arg in ('delta_zip','delta_manifest','delta_signature','capability_raw',
                'capability_signature','pinned_public_key','signing_private_key',
                'installed_updater','output_dir'):
        p.add_argument('--' + arg.replace('_','-'), type=Path, required=True)
    for arg in ('app_id','base_version','target_version','publisher_thumbprint'):
        p.add_argument('--' + arg.replace('_','-'), required=True)
    args = p.parse_args(argv)
    if sys.platform != 'win32':
        p.error('PyInstaller ve Authenticode imzalama için Windows gerekli')
    result = build_signed_patch_exe(**vars(args))
    print(json.dumps({'patch_exe': str(result[0]),
                      'patch_manifest': str(result[1]),
                      'patch_signature': str(result[2]),
                      'installation_enabled': False}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
