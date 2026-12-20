"""Check an independent signed Windows acceptance record against expected context."""
import argparse
import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'packpilot_core' / 'modules')]
from packpilot_core.services.acceptance_registry import review_acceptance
from packpilot_core.storage import read_json_safe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('document','signature','trusted-test-key','artifact','expected-context'):
        parser.add_argument('--'+name, required=True)
    args = parser.parse_args()
    try:
        data = review_acceptance(args.document, args.signature, args.trusted_test_key,
                                 args.artifact, expected_context=read_json_safe(args.expected_context,max_bytes=65536))
    except (ValueError,OSError,UnicodeError) as exc:
        print('Kabul kaydı reddedildi:', exc, file=sys.stderr)
        return 1
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
