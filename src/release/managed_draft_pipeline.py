"""Operator-authorized local sign -> GitHub draft -> independent remote verification.

This command never publishes a release or merges a pull request.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
from path_safety import resolve_existing
import argparse
import json
from pathlib import Path


def prepare_draft(job, config, trusted_key, *, app, authorized=False):
    if not authorized:
        raise ValueError('İmzalama ve GitHub taslağı için açık onay gerekli')
    from job_lock import operation_scope
    with operation_scope(job, operation='draft'):
        return _prepare_draft(job, config, trusted_key, app=app, authorized=authorized)


def _prepare_draft(job, config, trusted_key, *, app, authorized=False):
    if not authorized:
        raise ValueError('GitHub taslağı ve dosya yüklemesi için açık onay gerekli')
    from common_job_workspace import validate, state
    from common_job_sign import execute as sign
    from common_release_job import release_plan, draft, verify_draft
    from common_release_signature_review import review
    from signing_manager import key_status

    path, owner = validate(job, app=app)
    steps = state(path)['steps']
    if not all(steps.get(step) for step in ('source', 'test', 'build')):
        raise ValueError('Kaynak, test ve derleme kanıtları tamamlanmalı')
    if any(step in steps for step in ('publish', 'remote_verify')):
        raise ValueError('Yayımlanmış iş tekrar taslak olarak oluşturulamaz')
    if not steps.get('sign') and not key_status(config, app):
        raise ValueError('Uygulamaya özel kayıtlı Ed25519 anahtarı bulunamadı')
    trusted = resolve_existing(Path(trusted_key))
    if trusted.suffix.lower() != '.pem' or not trusted.is_file():
        raise ValueError('Güvenilir Ed25519 açık anahtarı PEM dosyası olmalı')
    print('[1/3] Doğrulanmış Setup Ed25519 ile imzalanıyor', flush=True)
    if not steps.get('sign'):
        sign(path, config, trusted)
    else:
        from packpilot_core.services.execution_engine import require_local_evidence
        require_local_evidence(path, 'draft', trusted_key=trusted)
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
