"""Windows-only READ-ONLY check. No installation or publication capability."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from windows_binary_patch_preflight import inspect_binary_patch_preflight


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    for name in ('archive', 'manifest', 'signature', 'pinned-public-key', 'installed-root', 'expected-exe'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--app-pid', type=int, required=True)
    parser.add_argument('--wait-seconds', type=int, default=0)
    args = parser.parse_args(argv)
    try:
        result = inspect_binary_patch_preflight(
            archive=Path(args.archive).read_bytes(),
            manifest=Path(args.manifest).read_bytes(),
            signature=Path(args.signature).read_bytes(),
            pinned_public_key=args.pinned_public_key,
            installed_root=args.installed_root,
            app_pid=args.app_pid,
            expected_exe=args.expected_exe,
            wait_seconds=args.wait_seconds)
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))
        # 0 means only a successful read-only observation, NOT install acceptance.
        return 0 if result['ready'] else 2
    except Exception as exc:
        print(json.dumps({'ready': False, 'reason': type(exc).__name__,
                          'installation_enabled': False}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
