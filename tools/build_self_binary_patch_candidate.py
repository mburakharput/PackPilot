"""Offline signed binary-patch *candidate* builder; never installs or publishes."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from self_binary_patch_bundle import build_binary_patch_candidate


def main(argv=None):
    parser = argparse.ArgumentParser(description='PackPilot imzalı ikili yama adayı (kurulum yapmaz)')
    for flag in ('old', 'new', 'base-version', 'target-version', 'private-key', 'public-key', 'output'):
        parser.add_argument('--' + flag, required=True)
    args = parser.parse_args(argv)
    result = build_binary_patch_candidate(
        old_root=args.old, new_root=args.new, base_version=args.base_version,
        target_version=args.target_version, signing_private_key=args.private_key,
        pinned_public_key=args.public_key, output_dir=args.output)
    print(json.dumps({'status': 'candidate-only', 'installation_enabled': False,
                      'files': [str(p) for p in result]}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
