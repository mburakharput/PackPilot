"""Background signing worker entrypoint; paths only, no private material in logs."""
import argparse
from signing_manager import sign_artifact, SigningError


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument('--config', required=True)
    p.add_argument('--app', required=True)
    p.add_argument('--artifact', required=True)
    args = p.parse_args(argv)
    try:
        result = sign_artifact(args.config, args.app, args.artifact)
    except (SigningError, OSError) as exc:
        print(f'İmzalama başarısız: {exc}')
        return 1
    print('Yerel Ed25519 imza doğrulandı. RESMÎ YAYIN YAPILMADI.')
    print('SHA-256:', result['sha256'])
    print('İmza dosyası:', result['signature'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
