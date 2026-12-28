"""Read-only release discovery CLI; prints verified metadata, NEVER installs."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from previous_packpilot_release import BaselineUnavailable, discover_previous_release


def main(argv=None):
    parser = argparse.ArgumentParser(description='Önceki imzalı PackPilot yayınını salt okunur doğrula')
    parser.add_argument('--repository', required=True, help='Yalnızca yayın deposu sahibi/depo')
    parser.add_argument('--target-version', required=True)
    parser.add_argument('--trusted-public-key', default=str(Path(__file__).resolve().parent.parent / 'assets' / 'keys' / 'package-pilotage-update.pub'))
    args = parser.parse_args(argv)
    try:
        print(json.dumps(discover_previous_release(args.repository, args.target_version,
                                                   args.trusted_public_key), ensure_ascii=False, indent=2))
    except BaselineUnavailable as exc:
        print(f'GÜVENLİ DURDURMA: {exc}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
