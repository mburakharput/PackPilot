"""Create an optional signed files sidecar; no remote mutation or install."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from packpilot_file_inventory import create_inventory, sign_inventory, verify_inventory, sidecar_names


def main(argv=None):
    p = argparse.ArgumentParser(description='PackPilot derlenmiş dosya envanterini imzala')
    p.add_argument('--snapshot', required=True, help='Derlenmiş uygulamanın bağımsız dosya klasörü')
    p.add_argument('--setup', required=True)
    p.add_argument('--version', required=True)
    p.add_argument('--private-key', required=True)
    p.add_argument('--trusted-public-key', default=str(Path(__file__).resolve().parent.parent / 'assets' / 'keys' / 'package-pilotage-update.pub'))
    p.add_argument('--output-dir', required=True)
    args = p.parse_args(argv)
    try:
        filenames = sidecar_names(args.version)
        directory = Path(args.output_dir).absolute()
        if not directory.is_dir() or directory.is_symlink():
            raise ValueError('Çıkış klasörü önceden mevcut, normal klasör olmalı')
        destinations = [directory / name for name in filenames]
        if any(file.exists() or file.is_symlink() for file in destinations):
            raise ValueError('Var olan imzalı envanterin üzerine yazılamaz')
        raw = create_inventory(args.snapshot, args.setup, args.version)
        signature = sign_inventory(raw, args.private_key, args.trusted_public_key)
        verify_inventory(raw, signature, args.trusted_public_key, args.setup, args.version, snapshot=args.snapshot)
        # Exclusive creation; never overwrite user-provided output files.
        try:
            with destinations[0].open('xb') as target:
                target.write(raw)
            with destinations[1].open('xb') as target:
                target.write(signature.encode('ascii'))
        except Exception:
            # Remove only what this call created, without touching a competing file.
            if destinations[0].exists() and destinations[0].read_bytes() == raw:
                destinations[0].unlink()
            raise
        print('\n'.join(str(file) for file in destinations))
        return 0
    except (ValueError, OSError) as exc:
        print(f'GÜVENLİ DURDURMA: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
