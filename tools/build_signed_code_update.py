"""Create a signed, complete pure-Python PackPilot code snapshot.

Usage on the trusted release/build machine:
 python tools/build_signed_code_update.py --version 1.3.25 \
   --runtime-base 1.3.24 --private-key C:/secure/packpilot.pem \
   --output C:/release/code-update-1.3.25
This tool NEVER publishes, installs, enrolls, or creates a signing key.
"""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', required=True)
    parser.add_argument('--runtime-base', required=True)
    parser.add_argument('--private-key', required=True, type=Path)
    parser.add_argument('--source', default=ROOT, type=Path)
    parser.add_argument('--policy', default=ROOT / 'update-policy.json', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args(argv)
    from signed_code_overlay import create_code_archive, verify_code_overlay
    doc = create_code_archive(args.source, args.output, args.policy, args.private_key,
                              runtime_base=args.runtime_base, version=args.version)
    # Re-verify exactly what was written, using only the installed public key.
    verified = verify_code_overlay(args.output.parent.parent, args.policy,
                                   min_version=args.runtime_base) if (
        args.output.name == 'active' and args.output.parent.name == 'code-updates') else None
    if verified is None:
        # Generic output folders are deliberately not considered installed.
        import hashlib
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        from secure_update import load_policy
        _, public = load_policy(args.policy)
        raw = (args.output / 'manifest.json').read_bytes()
        public.verify((args.output / 'manifest.sig').read_bytes(), raw)
        payload = (args.output / 'code.zip').read_bytes()
        if hashlib.sha256(payload).hexdigest() != doc['archive_sha256']:
            raise ValueError('Çıkışta kod paketi özeti uyuşmadı')
    print(f"CODE_UPDATE_VERIFIED=version={doc['version']};modules={len(doc['files'])};"
          f"bytes={doc['archive_size']};output={args.output}")
    print('CODE_UPDATE_INSTALL=disabled; explicit verified Windows transaction required')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
