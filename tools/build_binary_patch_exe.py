"""Windows only, signed r400 EXE packager. No install or publish commands."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from binary_patch_exe_builder import build_binary_patch_exe


def main(argv=None):
    parser = argparse.ArgumentParser(description='PackPilot ikili Yama EXE (yalnızca doğrulama)')
    for name in ('candidate-zip', 'candidate-manifest', 'candidate-signature',
                 'pinned-public-key', 'signing-private-key', 'output-dir',
                 'publisher-thumbprint'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args(argv)
    targets = build_binary_patch_exe(**{key.replace('-', '_'): value for key, value in vars(args).items()})
    print(json.dumps({'files': [str(p) for p in targets], 'installation_enabled': False}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
