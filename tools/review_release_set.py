"""Read-only release-set candidate inspection; no network or publication."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'packpilot_core' / 'modules')]
from packpilot_core.services.release_set import verify_release_set


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ('document','signature','trusted-key','directory','app','channel','architecture','installed-version'):
        p.add_argument('--'+name, required=True)
    p.add_argument('--repository-id', required=True, type=int)
    a = p.parse_args()
    try:
        result = verify_release_set(a.document,a.signature,a.trusted_key,a.directory,app=a.app,
            repository_id=a.repository_id,selected_channel=a.channel,selected_architecture=a.architecture,
            installed_version=a.installed_version)
    except (ValueError, OSError, UnicodeError) as exc:
        print('Yayın seti reddedildi:', exc, file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
