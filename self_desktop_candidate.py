"""Explicit Package Pilotage desktop-profile adapter to the common release engine.

Never compiles a second time, publishes, or accepts arbitrary generic projects.
The generic builder's actual source/test/build evidence must already verify.
"""
import argparse
import json
from pathlib import Path
import shutil


def prepare(generic_job, jobs, config, trusted_key, *, authorized=False):
    if not authorized:
        raise ValueError('Package Pilotage masaüstü adayını eşlemek ve imzalamak için açık onay gerekli')
    from common_job_workspace import create, validate, record, state
    from generic_job_evidence import inspect_job
    from recovery_storage import read, write
    from local_source_prepare import copy_project, _file_manifest, _source_fingerprint
    from build_receipt import sha256
    from common_updater_compatibility import packpilot_setup_name
    from packaging_contract import verify_pe_metadata
    from cryptography.hazmat.primitives import serialization
    from secure_update import load_policy
    source_job, owner = validate(generic_job, app='generic-project')
    checked = inspect_job(source_job)
    if not {'source', 'test', 'build'}.issubset(checked['verified_steps']):
        raise ValueError('Gerçek genel kaynak/test/derleme kanıtları eksik; eşleme yapılmadı')
    generic = read(source_job / 'generic-build.json')
    delivery = generic.get('delivery', {})
    version = owner['version']
    canonical_filename = packpilot_setup_name(version)
    legacy_candidate = (delivery.get('name') == 'Package-Pilotage'
                        and generic.get('artifact') == f'Package-Pilotage-{version}-Setup-x64.exe')
    approved_candidate = (delivery.get('name') == 'PackPilot' and delivery.get('architecture') == 'x64')
    if (delivery.get('app_id') != 'gh-mburakharput-packpilot'
            or delivery.get('format') != 'setup'
            or delivery.get('url') != 'https://github.com/mburakharput/PackPilot'
            or not (legacy_candidate or approved_candidate)):
        raise ValueError('Genel aday Package Pilotage masaüstü profiliyle eşleşmiyor')
    source = source_job / 'source'
    for name in ('main.py', 'secure_update.py', 'independent_updater.py', 'update-policy.json'):
        if not (source / name).is_file():
            raise ValueError('Package Pilotage kaynak/güncelleme sözleşmesi eksik')
    _, policy_key = load_policy(source / 'update-policy.json')
    trusted = serialization.load_pem_public_key(Path(trusted_key).read_bytes())
    fmt = (serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    if trusted.public_bytes(*fmt) != policy_key.public_bytes(*fmt):
        raise ValueError('Kuruluma gömülen güven kökü bağımsız yayın güveniyle uyuşmuyor')
    original = source_job / 'output' / generic['artifact']
    verify_pe_metadata(original, {'version': version, 'publisher': delivery['publisher']})
    path = create(jobs, 'packpilot', version)
    (path / 'source').rmdir()
    copy_project(source, path / 'source')
    files, _ = _file_manifest(path / 'source')
    digest = _source_fingerprint(files)
    if digest != generic['source_sha256']:
        raise ValueError('Masaüstü adayı test edilen kaynaktan farklı')
    write(path / 'local-inputs.json', {'files': files, 'source_sha256': digest}, exclusive=True)
    record(path, 'source', {'kind': 'local-snapshot', 'source_sha256': digest, 'commit': None})
    from local_delivery import execute_local_tests, recheck_inputs
    execute_local_tests(path)
    target = path / 'output' / canonical_filename
    with original.open('rb') as incoming, target.open('xb') as outgoing:
        shutil.copyfileobj(incoming, outgoing)
    if sha256(target) != generic['sha256'] or sha256(original) != generic['sha256']:
        raise ValueError('Gerçek derleme dosyasının kopyası değişti')
    recheck_inputs(path)
    from common_artifact_receipt import create as receipt
    built = receipt(target, 'packpilot', version, kind='windows')
    built.update(source_kind='local-snapshot', source_sha256=digest)
    write(target.with_name(target.name + '.receipt.json'), built, exclusive=True)
    record(path, 'build', {'artifact': target.name, 'receipt': built})
    from managed_job_evidence import require_candidate
    require_candidate(path, app='packpilot', trusted_key=trusted_key)
    from common_job_sign import execute as sign
    sign(path, config, trusted_key)
    from common_release_job import release_plan
    from common_release_signature_review import review
    plan = release_plan(path)
    review(plan, trusted_key)
    return {'job': str(path), 'version': version, 'plan': plan, 'signed': True,
            'published': False, 'release_eligible': False, 'windows_acceptance_required': True}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--generic-job', required=True, type=Path)
    parser.add_argument('--jobs', required=True, type=Path)
    parser.add_argument('--config', required=True, type=Path)
    parser.add_argument('--trusted-key', required=True, type=Path)
    parser.add_argument('--authorized', action='store_true')
    args = parser.parse_args(argv)
    from job_lock import locked
    with locked(args.generic_job):
        result = prepare(args.generic_job, args.jobs, args.config, args.trusted_key, authorized=args.authorized)
    print(json.dumps(result, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__':
    main()
