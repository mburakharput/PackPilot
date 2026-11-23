"""Offline signed delivery ZIP generator (NO install, NO publish, NO EXE)."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from delivery_delta_builder import build_signed_delivery_delta, verify_signed_delivery_delta


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('app-id', 'base-version', 'target-version', 'old-root', 'new-root',
                 'installed-updater', 'capability', 'capability-signature',
                 'pinned-public-key', 'signing-private-key', 'output-dir'):
        p.add_argument('--' + name, required=True)
    args = p.parse_args(argv)
    paths = build_signed_delivery_delta(
        app_id=args.app_id, base_version=args.base_version, target_version=args.target_version,
        old_root=Path(args.old_root), new_root=Path(args.new_root),
        installed_updater=Path(args.installed_updater),
        capability_raw=Path(args.capability).read_bytes(),
        capability_signature=Path(args.capability_signature).read_bytes(),
        pinned_public_key=Path(args.pinned_public_key),
        signing_private_key=Path(args.signing_private_key), output_dir=Path(args.output_dir),
    )
    verify_signed_delivery_delta(paths[0].read_bytes(), paths[1].read_bytes(),
                                 paths[2].read_bytes(), Path(args.pinned_public_key),
                                 app_id=args.app_id, base_version=args.base_version,
                                 target_version=args.target_version,
                                 installed_updater=Path(args.installed_updater))
    for path in paths:
        print(path)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
