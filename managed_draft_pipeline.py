"""Operator-authorized local sign -> GitHub draft -> independent remote verification.

This command never publishes a release or merges a pull request.
"""
from path_safety import resolve_existing
import argparse
import json
from pathlib import Path


def prepare_draft(job, config, trusted_key, *, app, authorized=False):
    if not authorized:
        raise ValueError('GitHub taslağı ve dosya yüklemesi için açık onay gerekli')
    from common_job_workspace import validate, state
    from common_job_sign import execute as sign
    from common_release_job import release_plan, draft, verify_draft
    from common_release_signature_review import review
    from signing_manager import key_status

    path, owner = validate(job, app=app)
    if not all(state(path)['steps'].get(step) for step in ('source', 'test', 'build')):
        raise ValueError('Kaynak, test ve derleme kanıtları tamamlanmalı')
    if not key_status(config, app):
        raise ValueError('Uygulamaya özel kayıtlı Ed25519 anahtarı bulunamadı')
    trusted = resolve_existing(Path(trusted_key))
    if trusted.suffix.lower() != '.pem' or not trusted.is_file():
        raise ValueError('Güvenilir Ed25519 açık anahtarı PEM dosyası olmalı')
    print('[1/3] Doğrulanmış Setup Ed25519 ile imzalanıyor', flush=True)
    sign(path, config, trusted)
    plan = release_plan(path)
    review(plan, trusted)
    print('[2/3] GitHub taslağı oluşturuluyor ve dosyalar doğrulanıyor', flush=True)
    created = draft(path, (), trusted, authorized=True)
    print('[3/3] Uzak GitHub dosyaları yeniden doğrulanıyor', flush=True)
    verification = verify_draft(path, trusted)
    if not verification.get('verified') or verification.get('draft') is not True:
        raise ValueError('GitHub taslağının uzak dosya doğrulaması başarısız')
    return {'app': owner['app'], 'version': owner['version'], 'job': str(path),
            'repository': plan['repository'], 'tag': plan['tag'], 'draft': True,
            'remote_verified': True, 'published': False, 'files': len(plan['files'])}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', required=True)
    parser.add_argument('--app', required=True)
    parser.add_argument('--config', required=True)
    parser.add_argument('--trusted-key', required=True)
    parser.add_argument('--approve-draft', action='store_true')
    args = parser.parse_args(argv)
    try:
        result = prepare_draft(args.job, args.config, args.trusted_key,
                               app=args.app, authorized=args.approve_draft)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        return 0
    except (ValueError, OSError, KeyError, RuntimeError) as exc:
        print('TASLAK ZİNCİRİ DURDURULDU:', exc, flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
