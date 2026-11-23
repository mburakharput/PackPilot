"""Fixed child-only health witness for disposable patch sessions (r399)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from offline_patch_health import inspect_disposable_snapshot


def main(argv=None):
    parser = argparse.ArgumentParser(description='PackPilot izolasyonlu yama sağlık provası')
    for name in ('session', 'workspace', 'pinned-public-key', 'challenge'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args(argv)
    try:
        receipt = inspect_disposable_snapshot(session=args.session, workspace=args.workspace,
            pinned_public_key=args.pinned_public_key, challenge=args.challenge)
    except Exception as exc:
        print(json.dumps({'status': 'rejected', 'reason': type(exc).__name__,
                         'installation_enabled': False}), file=sys.stderr)
        return 2
    print(json.dumps(receipt, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
