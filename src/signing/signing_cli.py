"""Background signing worker entrypoint; paths only, no private material in logs."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import hashlib
import json
from pathlib import Path
from signing_manager import sign_artifact, SigningError


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('--config', required=True)
    p.add_argument('--app', required=True)
    p.add_argument('--artifact', required=True)
    p.add_argument('--expected-sha256', default='')
    p.add_argument('--external-journal', action='store_true')
    p.add_argument('--external-preflight-ui', action='store_true')
    args = p.parse_args(argv)
    try:
        if args.external_journal:
            from external_signing_journal import stage_message
            from external_local_signing import inspect_external_artifact
            from signing_manager import key_status, inspect_key
            # No UI-only proof is trusted: recheck the chosen bytes and the
            # pinned Ed25519 key inside the actual signing process.
            if not args.external_preflight_ui:
                print(stage_message(1), flush=True)
            artifact, observed_sha = inspect_external_artifact(args.artifact)
            if not args.external_preflight_ui:
                print(stage_message(2), flush=True)
            if not args.app.startswith('external-') or len(args.app) <= len('external-'):
                raise SigningError('Dış paket kimliği geçersiz')
            if not args.external_preflight_ui:
                print(stage_message(3), flush=True)
            key = key_status(args.config, args.app)
            if key is None or inspect_key(key['path'])['fingerprint'] != key['fingerprint']:
                raise SigningError('Kayıtlı Ed25519 anahtarı doğrulanamadı')
            if not args.external_preflight_ui:
                print(stage_message(4), flush=True)
            if not args.expected_sha256 or observed_sha != args.expected_sha256:
                raise SigningError('Dış paket SHA-256 özeti değişmiş veya eksik')
        if args.expected_sha256:
            if len(args.expected_sha256) != 64 or any(x not in '0123456789abcdef' for x in args.expected_sha256):
                raise SigningError('Beklenen paket özeti geçersiz')
            if __import__('build_receipt').sha256(args.artifact) != args.expected_sha256:
                raise SigningError('İmzalanacak paket, doğrulanmış derleme çıktısından farklı')
        if args.external_journal:
            print(stage_message(5), flush=True)
        result = sign_artifact(args.config, args.app, args.artifact)
        if args.expected_sha256 and result['sha256'] != args.expected_sha256:
            raise SigningError('İmzalama sırasında dosya değişti')
        if args.external_journal:
            # sign_artifact has produced and verified the detached signature.
            print(stage_message(6), flush=True)
    except (SigningError, OSError) as exc:
        print(f'İmzalama başarısız: {exc}')
        return 1
    print('Yerel Ed25519 imza doğrulandı. RESMÎ YAYIN YAPILMADI.')
    print('SHA-256:', result['sha256'])
    print('İmza dosyası:', result['signature'])
    if args.expected_sha256:
        print('EXPERT_LOCAL_SIGNATURE=' + json.dumps({
            'app': args.app, 'artifact': str(Path(args.artifact)),
            'signature': result['signature'], 'sha256': result['sha256'],
            'fingerprint': result['fingerprint']}, ensure_ascii=False), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
