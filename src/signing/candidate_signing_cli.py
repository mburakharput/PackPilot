"""Local reviewed-candidate signing; never publishes or dispatches workflows."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
from pathlib import Path
from candidate_signing import sign_reviewed_candidate
from signing_manager import SigningError


def main(argv=None):
    parser = argparse.ArgumentParser()
    for name in ('config', 'app', 'artifact', 'candidate', 'trusted-public-key'):
        parser.add_argument('--' + name, required=True)
    parser.add_argument('--operator-approved', action='store_true')
    args = parser.parse_args(argv)
    try:
        candidate = json.loads(Path(args.candidate).read_text(encoding='utf-8'))
        result = sign_reviewed_candidate(args.config, args.app, args.artifact, candidate,
            args.trusted_public_key, operator_approved=args.operator_approved)
    except (OSError, ValueError, json.JSONDecodeError, SigningError) as exc:
        # Avoid emitting secret-bearing exception strings from arbitrary crypto backends.
        print('Aday imzalama başarısız; kaynak, anahtar ve aday bilgilerini kontrol edin.')
        return 1
    print('Yerel aday imzası doğrulandı; yayın yapılmadı.')
    print('SHA-256:', result['sha256'])
    print('İmza dosyası:', Path(result['signature']).name)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
