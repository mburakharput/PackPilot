"""Create a signed, complete pure-Python PackPilot code snapshot.

Usage on the trusted release/build machine:
 python tools/build_signed_code_update.py --version 1.3.25 \
   --runtime-base 1.3.24 --private-key C:/secure/packpilot.pem \
   --output C:/release/code-update-1.3.25
This tool NEVER publishes, installs, enrolls, or creates a signing key.
"""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', required=True)
    parser.add_argument('--runtime-base', required=True)
    parser.add_argument('--private-key', required=True, type=Path)
    parser.add_argument('--source', default=ROOT, type=Path)
    parser.add_argument('--policy', default=ROOT / 'update-policy.json', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--package-aware-runtime', action='store_true',
                        help='Şema 2: yalnız 1.3.25+ paket destekli yeni Setup tabanı için')
    args = parser.parse_args(argv)
    from signed_code_overlay import create_code_archive, verify_code_directory, PACKAGE_SCHEMA, SCHEMA
    doc = create_code_archive(args.source, args.output, args.policy, args.private_key,
                              runtime_base=args.runtime_base, version=args.version,
                              schema=PACKAGE_SCHEMA if args.package_aware_runtime else SCHEMA)
    # Same signature, schema, inventory, size and per-file validation as startup.
    verified, _ = verify_code_directory(args.output, args.policy, min_version=args.runtime_base)
    if verified != doc:
        raise ValueError('Çıkış kod paketi makbuzuyla uyuşmuyor')
    print(f"CODE_UPDATE_VERIFIED=version={doc['version']};modules={len(doc['files'])};"
          f"bytes={doc['archive_size']};output={args.output}")
    print('CODE_UPDATE_INSTALL=disabled; explicit verified Windows transaction required')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
