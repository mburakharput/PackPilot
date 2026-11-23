"""Read-only-to-installed-snapshot offline PackPilot binary patch rehearsal CLI."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from self_binary_patch_rehearsal import rehearse_binary_patch_candidate


def main(argv=None):
    parser = argparse.ArgumentParser(description='İmzalı ikili yamayı geçici kopyada dene; kurulum yapmaz')
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--signature', type=Path, required=True)
    parser.add_argument('--pinned-public-key', type=Path, required=True)
    parser.add_argument('--old-snapshot', type=Path, required=True)
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--simulate-failure-at', type=int)
    parser.add_argument('--simulate-health-failure', action='store_true')
    args = parser.parse_args(argv)
    try:
        report = rehearse_binary_patch_candidate(
            archive=args.archive.read_bytes(), manifest=args.manifest.read_bytes(),
            signature=args.signature.read_bytes(),
            pinned_public_key=args.pinned_public_key, old_root=args.old_snapshot,
            workspace=args.workspace,
            simulate_failure_at=args.simulate_failure_at,
            simulate_health_failure=args.simulate_health_failure)
    except Exception as exc:
        print('Yama provası başarısız: ' + str(exc), file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
