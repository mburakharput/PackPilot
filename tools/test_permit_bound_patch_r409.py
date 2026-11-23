"""Offline-only permit-bound acceptance. NO live install command exists."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from permit_bound_patch_acceptance import run_permit_bound_offline_acceptance


def main(argv=None):
    parser = argparse.ArgumentParser(description='İmzalı ikili yama: yalnızca izole kabul provası')
    parser.add_argument('--archive', required=True)
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--signature', required=True)
    parser.add_argument('--permit', required=True)
    parser.add_argument('--permit-signature', required=True)
    parser.add_argument('--pinned-public-key', required=True)
    parser.add_argument('--old-snapshot', required=True)
    parser.add_argument('--workspace', required=True)
    parser.add_argument('--interrupt-after', type=int)
    parser.add_argument('--simulated-health-ok', action='store_true')
    args = parser.parse_args(argv)
    try:
        result = run_permit_bound_offline_acceptance(
            archive=args.archive, manifest=args.manifest, signature=args.signature,
            permit=args.permit, permit_signature=args.permit_signature,
            pinned_public_key=args.pinned_public_key,
            old_snapshot=args.old_snapshot, workspace=args.workspace,
            interrupt_after=args.interrupt_after,
            health_ok=args.simulated_health_ok)
    except Exception as error:
        # Do not print sensitive paths or child stderr in a public test report.
        print(json.dumps({'status': 'blocked', 'installation_enabled': False,
                          'error_type': type(error).__name__}), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    sys.exit(main())
