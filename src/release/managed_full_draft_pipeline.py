"""Create a freshly tested Windows candidate, sign, upload draft and verify it.

Requires explicit operator authorization. NEVER publishes a release or merges a PR.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
from path_safety import resolve_existing
import argparse
import json
from pathlib import Path


def prepare_full_draft(jobs, app, version, signing_config, trusted_key, *, authorized=False,
                       candidate_builder=None, draft_builder=None):
    if not authorized:
        raise ValueError('Derleme, imzalama ve GitHub taslağı için açık onay gerekli')
    if not app or not version or not str(version).strip():
        raise ValueError('Uygulama ve sürüm gerekli')
    built_in_candidate = candidate_builder is None
    if built_in_candidate:
        from managed_candidate_pipeline import prepare_candidate
        candidate_builder = prepare_candidate
    if draft_builder is None:
        from managed_draft_pipeline import prepare_draft
        draft_builder = prepare_draft
    # Never let an existing PR working tree or older job become the source.
    print('[1/2] GitHub main kaynağı → test → yeni Setup', flush=True)
    if built_in_candidate:
        candidate = candidate_builder(Path(jobs), app, version,
                                      signing_config=signing_config)
    else:
        candidate = candidate_builder(Path(jobs), app, version)
    job = candidate['job']
    print('JOB_CREATED=' + str(job), flush=True)
    # A failed build must never upload a draft. A failed draft leaves a fully
    # traceable local candidate for manual diagnosis, without publishing.
    print('[2/2] Ed25519 imza → GitHub TASLAĞI → uzak doğrulama', flush=True)
    try:
        result = draft_builder(job, signing_config, trusted_key, app=app, authorized=True)
    except Exception as exc:
        raise RuntimeError('Testli aday hazır: ' + str(job) + '. '
                           'İmza veya taslak aşaması durdu; resmî yayın yapılmadı. ' + str(exc)) from exc
    if not result.get('remote_verified') or result.get('draft') is not True or result.get('published') is not False:
        raise ValueError('Taslak/uzak doğrulama güvenlik koşulları sağlanmadı; yayın yapılmadı')
    return dict(result, candidate_job=str(job), next='Taslak hazır; resmî yayın ayrı onay gerektirir')



def preflight_signing(app, signing_config, trusted_key):
    """Reject a missing or mismatched signing key before expensive compilation."""
    from signing_manager import key_status, inspect_key
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    from hashlib import sha256

    record = key_status(signing_config, app)
    if not record:
        raise ValueError('Bu uygulamaya özel Ed25519 imza anahtarı tanıtılmamış')
    info = inspect_key(record['path'])
    if info['fingerprint'] != record['fingerprint']:
        raise ValueError('Kayıtlı anahtarın parmak izi değişmiş; derleme başlamadı')
    public_path = resolve_existing(Path(trusted_key).expanduser())
    if not public_path.is_file() or public_path.suffix.lower() != '.pem':
        raise ValueError('Bağımsız güvenilir açık anahtar PEM dosyası gerekli')
    public = serialization.load_pem_public_key(public_path.read_bytes())
    if not isinstance(public, Ed25519PublicKey):
        raise ValueError('Güvenilir açık anahtar Ed25519 türünde olmalı')
    digest = sha256(public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).hexdigest()
    if digest != record['fingerprint']:
        raise ValueError('Güvenilir açık anahtar kayıtlı anahtarla eşleşmiyor; derleme başlamadı')
    print('ÖN KONTROL: Ed25519 ve bağımsız açık anahtar eşleşiyor', flush=True)
    return digest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--app', required=True)
    parser.add_argument('--version', required=True)
    parser.add_argument('--jobs', type=Path, default=Path(__file__).resolve().parents[2] / 'Jobs')
    parser.add_argument('--config', required=True)
    parser.add_argument('--trusted-key', required=True)
    parser.add_argument('--approve-draft', action='store_true')
    args = parser.parse_args(argv)
    try:
        preflight_signing(args.app, args.config, args.trusted_key)
        result = prepare_full_draft(args.jobs, args.app, args.version, args.config,
                                    args.trusted_key, authorized=args.approve_draft)
        print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)
        return 0
    except (ValueError, RuntimeError, OSError, KeyError) as exc:
        print('ZİNCİR DURDURULDU:', exc, flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
