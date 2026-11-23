"""r403 CLI: GitHub published baseline -> signed candidate, no publish/install."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from packpilot_auto_patch_pipeline import create_patch_from_release


def main(argv=None):
    p = argparse.ArgumentParser(description='PackPilot: imzalı eski yayından yerel yama üret')
    for field in ('repo', 'version', 'new-root', 'private-key', 'public-key', 'output'):
        p.add_argument('--' + field, required=True)
    p.add_argument('--build-exe', action='store_true')
    p.add_argument('--confirm-local-build', action='store_true')
    p.add_argument('--publisher-thumbprint')
    args = p.parse_args(argv)
    if not args.confirm_local_build:
        p.error('Yerel üretim için --confirm-local-build açıkça belirtilmeli')
    report = create_patch_from_release(
        release_repository=args.repo, target_version=args.version,
        new_root=args.new_root, signing_private_key=args.private_key,
        pinned_public_key=args.public_key, output_dir=args.output,
        build_exe=args.build_exe, publisher_thumbprint=args.publisher_thumbprint)
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
