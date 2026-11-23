"""r397 CLI: signed old Setup inventory + new frozen files => NON-INSTALLING patch."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from signed_inventory_patch_plan import build_from_signed_baseline


def main(argv=None):
    parser = argparse.ArgumentParser(description='İmzalı önceki sürümden yama adayı (kurulum/yayın yok)')
    for name in ('baseline-manifest', 'baseline-signature', 'baseline-setup',
                 'base-version', 'new-root', 'target-version', 'private-key',
                 'public-key', 'output'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args(argv)
    paths = build_from_signed_baseline(
        baseline_manifest=args.baseline_manifest, baseline_signature=args.baseline_signature,
        baseline_setup=args.baseline_setup, base_version=args.base_version,
        new_root=args.new_root, target_version=args.target_version,
        signing_private_key=args.private_key, pinned_public_key=args.public_key,
        output_dir=args.output)
    print(json.dumps({'status': 'signed-candidate-only', 'installation_enabled': False,
                      'publish_authorized': False, 'files': [str(p) for p in paths]}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
