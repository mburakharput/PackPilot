"""Explicitly authorized signing of a managed, tested build; never publishes."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
from path_safety import resolve_existing
import argparse
import json
from pathlib import Path


def sign_candidate(job, config, trusted_public_key, *, authorized=False):
    if not authorized:
        raise ValueError('İmzalama için açık kullanıcı onayı gerekli')
    from common_job_workspace import validate, state
    from common_job_sign import execute
    path, owner = validate(job)
    steps = state(path)['steps']
    if not all(name in steps for name in ('source', 'test', 'build')):
        raise ValueError('Kaynak, test ve derleme kanıtları eksik')
    trusted = resolve_existing(Path(trusted_public_key))
    if not trusted.is_file() or trusted.suffix.lower() != '.pem':
        raise ValueError('Güvenilir açık anahtar PEM dosyası gerekli')
    result = execute(path, config, trusted)
    return {'job': str(path), 'app': owner['app'], 'version': owner['version'],
            'signed': True, 'fingerprint': result['fingerprint'],
            'next': 'Yayın adayı ve uzak GitHub taslağı ayrıca doğrulanmalıdır'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', required=True)
    parser.add_argument('--config', required=True)
    parser.add_argument('--trusted-public-key', required=True)
    parser.add_argument('--authorized', action='store_true')
    args = parser.parse_args(argv)
    print(json.dumps(sign_candidate(args.job, args.config, args.trusted_public_key,
                                    authorized=args.authorized), ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
