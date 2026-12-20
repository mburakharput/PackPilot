"""Explicit operator CLI for the experimental Windows Sandbox build runner."""
import argparse
import json
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root), str(root/'packpilot_core'/'modules')]
from packpilot_core.services.sandbox_build import assess_sandbox_host, fingerprint, run_isolated_build


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action',required=True)
    sub.add_parser('status')
    fp = sub.add_parser('fingerprint'); fp.add_argument('directory',type=Path)
    run = sub.add_parser('run')
    for key in ('source','sdk','plan','destination'):
        run.add_argument(key,type=Path)
    run.add_argument('--approve-isolated-build',action='store_true')
    run.add_argument('--timeout',type=int,default=900)
    run.add_argument('--memory-mb',type=int,default=4096)
    args = parser.parse_args()
    if args.action == 'status':
        print(json.dumps(assess_sandbox_host(), ensure_ascii=False, indent=2)); return
    if args.action == 'fingerprint':
        print(fingerprint(args.directory)); return
    plan = json.loads(args.plan.read_text(encoding='utf-8-sig'))
    result = run_isolated_build(args.source,args.sdk,plan,args.destination,
        approved=args.approve_isolated_build,timeout=args.timeout,memory_mb=args.memory_mb,
        progress=lambda msg:print(msg,flush=True))
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__ == '__main__':
    main()
