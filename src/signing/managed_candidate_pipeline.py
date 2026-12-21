"""Prepare a source-pinned, tested Windows candidate in a single managed job.

Never signs or publishes. The managed job retains independent receipts and
cannot proceed after a failed step.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import json
from pathlib import Path


def prepare_candidate(jobs, app, version, *, signing_config=None):
    from common_job_source import prepare
    from common_recipe_audit import inspect_job
    from common_job_test import execute as test
    from common_job_build import execute as build
    from common_job_workspace import state, validate

    if not app or not version:
        raise ValueError('Uygulama ve sürüm gerekli')
    from operation_control import bind, checkpoint
    checkpoint('Kaynak hazırlama öncesi')
    path = prepare(jobs, app, version)
    bind(source=path / 'source', job=path)
    print('JOB_CREATED=' + str(path), flush=True)
    audit = inspect_job(path)
    if not audit.get('ready_for_build'):
        raise ValueError('Derleme tarifi hazır değil; iş korundu: ' + str(path))
    print('AŞAMA: Kaynak ve tarif denetimi geçti', flush=True)
    if signing_config is not None:
        # Expensive project tests/builds must not run if the installed updater
        # contract, selected release target or enrolled signing key disagrees.
        # This never modifies release-config.json or enrolls a new key.
        from automatic_signing import verify_signing_readiness
        checkpoint('İmza sözleşmesi ön kontrolü')
        verify_signing_readiness(app, path / 'source', signing_config,
                                 expected_version=version)
        print('SIGNING_PREFLIGHT=verified', flush=True)
    checkpoint('Test öncesi')
    test(path, authorized=True)
    print('AŞAMA: Test kanıtı oluşturuldu', flush=True)
    checkpoint('Derleme öncesi')
    build(path, authorized=True)
    print('AŞAMA: Derleme ve çıktı doğrulaması tamamlandı', flush=True)
    validate(path, app=app, version=version)
    current = state(path)['steps']
    if not all(k in current for k in ('source', 'test', 'build')):
        raise ValueError('Beklenen kaynak/test/derleme kanıtları eksik')
    return {'job': str(path), 'app': app, 'version': version,
            'artifact': current['build']['artifact'], 'tests': current['test']['tests'],
            'next': 'Bağımsız açık anahtar kontrolü ve Ed25519 imzalama; otomatik yayın YOK'}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--app', required=True)
    parser.add_argument('--version', required=True)
    parser.add_argument('--jobs', type=Path, default=Path(__file__).resolve().parents[2] / 'Jobs')
    parser.add_argument('--authorized', action='store_true')
    args = parser.parse_args(argv)
    if not args.authorized:
        parser.error('Kaynak alma, test ve derleme için açık kullanıcı onayı gerekli')
    print(json.dumps(prepare_candidate(args.jobs, args.app, args.version), ensure_ascii=False, indent=2), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
