"""r401 local builder entrypoint for all three PackPilot modes."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.signing.binary_patch_release_bridge import read_build_plan, run_local_build


def main(argv=None):
    p = argparse.ArgumentParser(description='PackPilot Yama EXE: yerel plan/doğrulama ve üretim')
    p.add_argument('operation', choices=('inspect', 'build'))
    p.add_argument('--plan', required=True)
    p.add_argument('--confirm-local-build', action='store_true')
    args = p.parse_args(argv)
    if args.operation == 'build' and not args.confirm_local_build:
        p.error('Üretim için --confirm-local-build gerekli')
    report = (run_local_build(args.plan) if args.operation == 'build' else read_build_plan(args.plan)[1])
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
