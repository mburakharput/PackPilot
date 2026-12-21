"""Sign a tested Mizansen bridge candidate with the legacy release trust key.

Never changes the stored per-app key and never publishes a release.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
import tempfile
from pathlib import Path

LEGACY_PUBLIC_KEY_HEX = '89827de7d64c2802ffc7095d3df77d92c0408090e494f02e98c2a58268fac304'


def sign_bridge(job, signing_config, legacy_private_key, *, authorized=False):
    if not authorized:
        raise ValueError('Köprü imzası için ayrı onay gerekli')
    from cryptography.hazmat.primitives import serialization
    from signing_manager import inspect_key, key_status
    from common_job_workspace import validate, state
    from common_job_sign import execute
    path, owner = validate(job, app='Mizansen')
    if not all(state(path)['steps'].get(x) for x in ('source', 'test', 'build')):
        raise ValueError('Kaynak, test ve derleme kanıtları gerekli')
    registered = key_status(signing_config, 'Mizansen')
    if not registered:
        raise ValueError('Mizansen yeni kalıcı imza anahtarı tanıtılmamış')
    info = inspect_key(legacy_private_key)
    raw = serialization.load_pem_public_key(info['public_pem']).public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    if raw.hex() != LEGACY_PUBLIC_KEY_HEX:
        raise ValueError('Seçilen özel anahtar eski Mizansen güven anahtarıyla eşleşmiyor')
    if info['fingerprint'] == registered['fingerprint']:
        raise ValueError('Köprüde kalıcı yeni Mizansen anahtarı kullanılamaz')
    # Ephemeral isolated config: original per-application enrollment is never modified.
    with tempfile.TemporaryDirectory(prefix='mizansen-bridge-') as tmp:
        root = Path(tmp)
        cfg = root / 'signing.json'
        cfg.write_text(json.dumps({'keys': {'Mizansen': {
            'path': info['path'], 'fingerprint': info['fingerprint']}}}), encoding='utf-8')
        trusted = root / 'legacy-public.pem'
        trusted.write_bytes(info['public_pem'])
        signed = execute(path, cfg, trusted)
    # Validate persistent record again after signing.
    if key_status(signing_config, 'Mizansen') != registered:
        raise ValueError('Kalıcı anahtar kaydı beklenmedik biçimde değişti')
    return {'job': str(path), 'version': owner['version'], 'app': 'Mizansen',
            'bridge_signed': True, 'fingerprint': signed['fingerprint'],
            'published': False, 'next': 'Eski kurulu sürümde doğrulama ve ayrı GitHub taslak/yayın onayı gerekli'}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--job', required=True)
    p.add_argument('--config', required=True)
    p.add_argument('--legacy-private-key', required=True)
    p.add_argument('--authorized', action='store_true')
    a = p.parse_args(argv)
    try:
        result = sign_bridge(a.job, a.config, a.legacy_private_key, authorized=a.authorized)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ValueError, RuntimeError, OSError, KeyError) as exc:
        print('KÖPRÜ İMZALAMA DURDURULDU:', exc)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
