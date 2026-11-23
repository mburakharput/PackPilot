"""Command-line offline rehearsal with durable journal. Does not install patches."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from self_binary_patch_recovery import (begin_offline_patch_transaction,
                                        finish_offline_patch_transaction)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Yalnızca izole kopyada, kalıcı günlükle yama provası')
    sub = parser.add_subparsers(dest='operation', required=True)
    begin = sub.add_parser('begin', help='Yeni bağımsız prova oturumu aç')
    for option in ('archive', 'manifest', 'signature', 'pinned-public-key', 'old-snapshot', 'workspace'):
        begin.add_argument('--' + option, required=True)
    begin.add_argument('--interrupt-after', type=int)
    begin.add_argument('--simulate-hard-exit', action='store_true',
        help='YALNIZCA izole provada, --interrupt-after adiminda test surecini aniden sonlandir')
    finish = sub.add_parser('recover', help='Eski oturumu güvenli geri al veya simüle sağlığı onayla')
    for option in ('session', 'workspace', 'pinned-public-key'):
        finish.add_argument('--' + option, required=True)
    finish.add_argument('--simulated-health-ok', action='store_true', help='Sadece PROVA başarılı sonucu; gerçek sağlık kanıtı değildir')
    args = parser.parse_args(argv)
    if args.operation == 'begin' and args.simulate_hard_exit and args.interrupt_after is None:
        parser.error('--simulate-hard-exit icin --interrupt-after gerekli')
    try:
        if args.operation == 'begin':
            result = begin_offline_patch_transaction(
                archive=Path(args.archive).read_bytes(),
                manifest=Path(args.manifest).read_bytes(),
                signature=Path(args.signature).read_bytes(),
                pinned_public_key=args.pinned_public_key,
                old_root=args.old_snapshot, workspace=args.workspace,
                interrupt_after=args.interrupt_after,
                _offline_crash_hook=(lambda _index: os._exit(86))
                if args.simulate_hard_exit else None)
        else:
            result = finish_offline_patch_transaction(
                session=args.session, workspace=args.workspace,
                pinned_public_key=args.pinned_public_key,
                simulated_health_ok=args.simulated_health_ok)
    except Exception as exc:
        print(json.dumps({'status': 'rejected', 'reason': type(exc).__name__,
                          'installation_enabled': False}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
