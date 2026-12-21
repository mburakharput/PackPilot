"""Publish a generic Setup only from independently verified project evidence."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

from build_receipt import sha256
from local_source_prepare import _path_has_link_component
from recovery_storage import read
from release_remote_integrity import gh

DRAFT_STAGES = ('Setup ve paket kanıtlarını doğrula', 'Yayın güvenini ve imza anahtarını doğrula',
                'Manifesti imzala ve imzayı doğrula', 'GitHub taslağını hazırla ve dosyaları yükle',
                'GitHub taslağındaki dosyaları doğrula')
PUBLISH_STAGES = ('Setup ve imzalı manifesti doğrula', 'Yayın onayını ve Windows test kanıtını denetle',
                  'Yayın geçmişini ve GitHub taslağını denetle', 'GitHub yayın durumunu güncelle',
                  'Yayımlanan dosyaları doğrula')


def load_profile(path, app, version, *, destination, delivery, setup_name):
    if not path or _path_has_link_component(path) or not Path(path).is_file() or Path(path).stat().st_size > 1024 * 1024:
        raise ValueError('Uygulamanın doğrulanmış yayın güven profili JSON dosyasını seçin.')
    data = read(path)
    applications = data.get('applications') if isinstance(data, dict) and data.get('schema') == 1 else None
    profile = applications.get(app) if isinstance(applications, dict) else None
    if not isinstance(profile, dict):
        raise ValueError('Güven profili bu uygulamaya ait bir kayıt içermiyor.')
    pin = profile.get('trusted_fingerprint', '')
    if not isinstance(pin, str) or not re.fullmatch(r'[a-f0-9]{64}', pin):
        raise ValueError('Güven profilinin Ed25519 parmak izi geçersiz.')
    if not profile.get('app_id') or profile['app_id'] != delivery.get('app_id'):
        raise ValueError('Setup uygulama kimliği güven profiliyle eşleşmiyor.')
    repo = profile.get('repository')
    if 'repository_id' in profile:
        from release_config_binding import verify_fields
        from release_center_profiles import configured_mapping
        selected_id = configured_mapping(Path.home() / '.package-pilotage' / 'release-center.json').get('default_repository_id')
        verify_fields(profile, destination.release_repository, selected_id)
    elif not isinstance(repo, str) or repo.casefold() != destination.release_repository.casefold():
        raise ValueError('Güven profilinin GitHub yayın deposu eşleşmiyor.')
    tag_pattern = profile.get('release_tag')
    profile_tag = tag_pattern.replace('{version}', version) if isinstance(tag_pattern, str) else None
    if profile_tag is None or profile_tag != destination.tag:
        shown_profile_tag = ascii(profile_tag[:160]) if profile_tag is not None else 'tanımsız'
        raise ValueError('Sürüm etiketi güven profiliyle eşleşmiyor. '
                         f'Hedef: {ascii(destination.tag[:160])}; profil: {shown_profile_tag}.')
    pattern = profile.get('manifest_name_pattern')
    product = profile.get('manifest_app')
    if not isinstance(pattern, str) or not isinstance(product, str) or not product.strip():
        raise ValueError('Manifest adı ve uygulama alanı güven profilinde belirtilmeli.')
    name = pattern.replace('{version}', version).replace('{stem}', Path(setup_name).stem)
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,160}\.json', name):
        raise ValueError('Manifest dosyası adı geçersiz.')
    return {**profile, 'manifest_name': name}


def trusted_public(path, pin):
    from cryptography.hazmat.primitives.serialization import load_pem_public_key, Encoding, PublicFormat
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    path = Path(path)
    if _path_has_link_component(path) or not path.is_file() or path.stat().st_size > 8192:
        raise ValueError('Bağımsız güvenilir Ed25519 açık anahtar dosyasını seçin.')
    public = load_pem_public_key(path.read_bytes())
    if not isinstance(public, Ed25519PublicKey) or hashlib.sha256(
            public.public_bytes(Encoding.Raw, PublicFormat.Raw)).hexdigest() != pin:
        raise ValueError('Açık anahtar uygulamanın bağımsız güven parmak iziyle eşleşmiyor.')
    return public


def package_evidence(artifact):
    from release_from_result import inspect_setup
    from generic_job_evidence import verify_delivery, inspect_job
    from generic_test_receipt import normalize
    package = inspect_setup(artifact)
    if not package['app'] or not package['destination']:
        raise ValueError('Setup kaynak deposunu tek bir kayıtlı yayın uygulamasıyla eşleştirin.')
    receipt = read(package['receipt'])
    normalized = normalize(package['artifact'], receipt)
    job = verify_delivery(package['artifact'], receipt, required=True)
    verified = set(inspect_job(job)['verified_steps'])
    missing = [title for step, title in (('source', 'Kaynak özeti'), ('test', 'Yürütülmüş proje testleri'),
               ('build', 'Derleme ve paket kaydı')) if step not in verified]
    if missing or not package['tested']:
        raise ValueError('Paketin mevcut iş kaydında eksik kanıt: ' + ', '.join(missing or ['proje testleri']))
    binding = receipt.get('release_config_binding')
    if binding is not None:
        from release_config_binding import effective_config, verify_fields
        from release_center_profiles import configured_mapping
        policy = effective_config(job / 'source', binding)
        selected_id = configured_mapping(Path.home() / '.package-pilotage' / 'release-center.json').get('default_repository_id')
        verify_fields(policy, package['destination'].release_repository, selected_id)
        if binding.get('payload_verified') is not True:
            raise ValueError('Setup içindeki yayın yapılandırması doğrulanmadı; yayın engellendi.')
    return package, receipt, normalized, job


def file_record(path):
    if _path_has_link_component(path) or not path.is_file():
        raise ValueError('Yayın dosyası eksik veya bağlantı içeriyor.')
    return {'name': path.name, 'path': str(path.absolute()), 'size': path.stat().st_size,
            'sha256': sha256(path)}


def release_setup_name(package, receipt):
    if package.get('updater_contract', package['app']) != 'packpilot':
        return package['artifact'].name
    from common_updater_compatibility import required_assets
    if receipt['delivery'].get('architecture') != 'x64':
        raise ValueError('PackPilot güncelleme yayını için x64 Setup gerekli.')
    return required_assets('packpilot', package['version'])[0]


def validate_packpilot_update_profile(package, job, profile):
    if package.get('updater_contract', package['app']) != 'packpilot':
        return
    from common_updater_compatibility import required_assets
    from secure_update import load_policy
    policy, _ = load_policy(job / 'source' / 'update-policy.json')
    _, manifest, _ = required_assets('packpilot', package['version'])
    from release_policy_compatibility import require_compatible
    from release_center_profiles import configured_mapping
    mapping = configured_mapping(Path.home() / '.package-pilotage' / 'release-center.json')
    require_compatible(policy, package['destination'].release_repository,
                       target_repository_id=mapping.get('default_repository_id'))
    if (profile['manifest_app'], profile['manifest_name'], profile['trusted_fingerprint']) != (
            policy['app'], manifest, policy['key_sha256']):
        raise ValueError('Yayın güveni PackPilot Setup içindeki güncelleme politikasıyla eşleşmiyor.')



def validate_bound_update_key(receipt, job, profile):
    binding = receipt.get('release_config_binding')
    if binding is None:
        return
    from release_config_binding import effective_config
    config = effective_config(job / 'source', binding)
    if 'signing_public_key' not in config:
        return
    key = config['signing_public_key']
    if (not isinstance(key, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', key)
            or key == '0' * 64 or hashlib.sha256(bytes.fromhex(key)).hexdigest() != profile['trusted_fingerprint']):
        raise ValueError('Paketin güncelleyici açık anahtarı güven profiliyle eşleşmiyor.')


def prepare(artifact, staging, config, profile_path, key_path, *, checked=None, progress=None):
    from universal_existing_package_review import verified_signing_key
    package, receipt, normalized, job = checked if checked is not None else package_evidence(artifact)
    target = package['destination']
    setup_name = release_setup_name(package, receipt)
    profile = load_profile(profile_path, package['app'], package['version'], destination=target,
                           delivery=receipt['delivery'], setup_name=setup_name)
    validate_packpilot_update_profile(package, job, profile)
    validate_bound_update_key(receipt, job, profile)
    print('EXPERT_RELEASE_CHECK=target', flush=True)
    public = trusted_public(key_path, profile['trusted_fingerprint'])
    private = verified_signing_key(config, package['app'], profile['trusted_fingerprint'])
    if progress:
        progress(3, 'Ed25519 anahtarı güncelleme güven kaydıyla eşleşti.')
    folder = Path(staging).absolute() / package['app'] / (target.tag + '-' + package['sha256'][:16])
    if _path_has_link_component(folder):
        raise ValueError('Yayın çalışma klasörü bağlantı içeriyor.')
    folder.mkdir(parents=True, exist_ok=True)
    setup = folder / setup_name
    if _path_has_link_component(setup):
        raise ValueError('Setup çıktı yolu bağlantı içeriyor.')
    if not setup.exists():
        import tempfile
        import os
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as outgoing:
            temp = Path(outgoing.name)
            try:
                with package['artifact'].open('rb') as incoming:
                    shutil.copyfileobj(incoming, outgoing)
            finally:
                outgoing.close()
                try:
                    if sha256(temp) == package['sha256']:
                        try:
                            if os.name == 'nt':
                                temp.rename(setup)  # Windows rename refuses an existing destination.
                            else:
                                os.link(temp, setup)
                        except FileExistsError:
                            pass
                finally:
                    temp.unlink(missing_ok=True)
    setup_record = file_record(setup)
    if setup_record['sha256'] != package['sha256']:
        raise ValueError('Yayın Setup’ı paket kaydıyla eşleşmiyor.')
    manifest = folder / profile['manifest_name']
    payload = (json.dumps({'schema': 1, 'app': profile['manifest_app'], 'version': package['version'],
                          'tag': target.tag, 'name': setup.name, 'size': setup_record['size'],
                          'sha256': package['sha256']}, sort_keys=True, separators=(',', ':')) + '\n').encode()
    signature = private.sign(payload)
    public.verify(signature, payload)
    contents = {manifest: payload, manifest.with_name(manifest.name + '.sig'): (signature.hex() + '\n').encode(),
                setup.with_name(setup.name + '.sha256'): (f'{package["sha256"]}  {setup.name}\n').encode()}
    for path, content in contents.items():
        if _path_has_link_component(path):
            raise ValueError('Yayın dosyası bağlantı içeriyor.')
        if not path.exists():
            with path.open('xb') as out:
                out.write(content)
        elif path.stat().st_size != len(content) or path.read_bytes() != content:
            raise ValueError('Var olan yayın dosyası doğrulanamadı: ' + path.name)
    return {'trust_profile': str(Path(profile_path).absolute()), 'public_key': str(Path(key_path).absolute()),
            'schema': 'universal-setup-v1', 'app': package['app'], 'version': package['version'],
            'repository': target.release_repository, 'source_repository': target.source_repository,
            'tag': target.tag, 'receipt': normalized, 'source_artifact': str(package['artifact']),
            'files': [setup_record, *[file_record(p) for p in contents]]}


def recheck(data):
    package, original, normalized, job = package_evidence(data['source_artifact'])
    target = package['destination']
    if (data['app'], data['version'], data['repository'], data['source_repository'], data['tag']) != (
            package['app'], package['version'], target.release_repository, target.source_repository, target.tag):
        raise ValueError('Yayın hedefi veya paket kimliği değişmiş.')
    files = data['files']
    if (data['receipt'] != normalized or len(files) != 4 or
            files[0]['name'] != release_setup_name(package, original) or files[0]['sha256'] != package['sha256'] or
            len({f['name'].casefold() for f in files}) != 4 or
            any(file_record(Path(f['path'])) != f for f in files)):
        raise ValueError('Yayın dosyası veya paket kanıtı değişmiş.')
    profile = load_profile(data['trust_profile'], data['app'], data['version'], destination=target,
                           delivery=original['delivery'], setup_name=files[0]['name'])
    validate_packpilot_update_profile(package, job, profile)
    validate_bound_update_key(original, job, profile)
    manifest, sig, checksum = [Path(f['path']) for f in files[1:]]
    if [p.name for p in (manifest, sig, checksum)] != [
            profile['manifest_name'], profile['manifest_name'] + '.sig', files[0]['name'] + '.sha256']:
        raise ValueError('Manifest, imza veya SHA-256 dosya adı güven profiline uymuyor.')
    if manifest.stat().st_size > 1024 * 1024 or sig.stat().st_size > 256 or checksum.stat().st_size > 1024:
        raise ValueError('Manifest yan dosyalarının boyutu geçersiz.')
    payload = manifest.read_bytes()
    from cryptography.exceptions import InvalidSignature
    try:
        trusted_public(data['public_key'], profile['trusted_fingerprint']).verify(
            bytes.fromhex(sig.read_text('ascii')), payload)
    except (InvalidSignature, ValueError) as exc:
        raise ValueError('Ed25519 manifest imzası geçersiz.') from exc
    if json.loads(payload) != {'schema': 1, 'app': profile['manifest_app'], 'version': data['version'],
                               'tag': data['tag'], 'name': files[0]['name'], 'size': files[0]['size'],
                               'sha256': files[0]['sha256']}:
        raise ValueError('İmzalı manifest bu Setup dosyasına ait değil.')
    if checksum.read_text('utf-8').strip() != f'{files[0]["sha256"]}  {files[0]["name"]}':
        raise ValueError('Setup SHA-256 yan dosyası uyuşmuyor.')
    return data


def stage(data, *, authorized, api=gh, progress=None):
    if not authorized:
        raise ValueError('GitHub taslağı için açık onay gerekli.')
    from common_release_draft import _upload_verified_plan
    recheck(data)
    if progress:
        progress(4, f"GitHub hedefi: {data['repository']} · {data['tag']} · {len(data['files'])} dosya")
    return _upload_verified_plan(data, notes='PackPilot doğrulanmış Windows Setup adayı.', api=api,
                                 before_verify=(lambda: progress(5)) if progress else None)


def publish(data, *, approval, first_release=False, test_evidence=None,
            test_signature=None, trusted_test_key=None, windows_test_override=None, api=gh, progress=None):
    from common_release_final import (approval_text, first_release_approval, _publish_verified_plan,
                                      require_windows_test)
    from release_signing_continuity import verify_previous
    if progress:
        progress(2)
    expected = approval_text(data)
    if approval != (first_release_approval(expected) if first_release else expected):
        raise ValueError('Son yayın onayı bu paket ve GitHub hedefine ait değil.')
    # Independent testing uses the original Setup and its receipt. The staged
    # publication copy may have a name fixed by the updater contract.
    check_data = {**data, 'files': [{'path': data['source_artifact']}]}
    windows_test = require_windows_test(
        check_data, approval, test_evidence=test_evidence, test_signature=test_signature,
        trusted_test_key=trusted_test_key, windows_test_override=windows_test_override)
    profile = read(data['trust_profile'])['applications'][data['app']]
    if progress:
        print('EXPERT_RELEASE_CHECK=mode:' + ('first' if first_release else 'update'), flush=True)
        print('EXPERT_RELEASE_CHECK=approval', flush=True)
        test_status = ('Windows testi için pakete bağlı açık atlama onayı doğrulandı.'
                       if windows_test['status'] == 'skipped-with-approval' else 'Bağımsız Windows test kanıtı doğrulandı.')
        progress(3, test_status, 'Yayın türü: ' + ('İlk yayın' if first_release else 'Mevcut sürümün güncellemesi'))
    if first_release:
        return {**_publish_verified_plan(data, api=api, first_release=True, manifest_app=profile['manifest_app'],
                                         progress=progress),
                'windows_test': windows_test}
    previous = verify_previous(data, data['public_key'], manifest_app=profile['manifest_app'],
                               manifest_pattern=profile['manifest_name_pattern'], api=api)
    return {**_publish_verified_plan(data, api=api, progress=progress), 'signing_continuity_from': previous,
            'windows_test': windows_test}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('draft', 'publish'))
    for name in ('artifact', 'staging', 'config'):
        parser.add_argument('--' + name, type=Path, required=True)
    for name in ('profile', 'key', 'key-directory', 'selected-key'):
        parser.add_argument('--' + name, type=Path)
    for name in ('sha256', 'app', 'version', 'repository', 'tag'):
        parser.add_argument('--expected-' + name)
    parser.add_argument('--prepare-signing-key', action='store_true')
    parser.add_argument('--approve-draft', action='store_true')
    parser.add_argument('--approval')
    parser.add_argument('--first-release', action='store_true')
    parser.add_argument('--test-evidence', type=Path)
    parser.add_argument('--test-signature', type=Path)
    parser.add_argument('--trusted-test-key', type=Path)
    parser.add_argument('--windows-test-override')
    args = parser.parse_args(argv)
    stages = DRAFT_STAGES if args.action == 'draft' else PUBLISH_STAGES

    def progress(number, *details):
        for detail in details:
            print(detail, flush=True)
        print(f'[{number}] {stages[number - 1]}', flush=True)

    try:
        if args.action == 'draft' and not args.approve_draft:
            raise ValueError('GitHub taslağı için açık onay gerekli.')
        if args.action == 'publish' and not args.approval:
            raise ValueError('Son yayın onayı gerekli.')
        if args.prepare_signing_key and args.action != 'draft':
            raise ValueError('Anahtar hazırlığı GitHub taslağından önce yapılmalı.')
        if not args.prepare_signing_key and not (args.profile and args.key):
            raise ValueError('Doğrulanmış güven profili ve yayın açık anahtarı gerekli.')
        progress(1)
        checked = package_evidence(args.artifact)
        package = checked[0]
        target = package['destination']
        print(f"Setup: {package['artifact'].name} · SHA-256: {package['sha256']}", flush=True)
        if args.action == 'draft':
            progress(2)
        expected = (args.expected_sha256, args.expected_app, args.expected_version,
                    args.expected_repository, args.expected_tag)
        if args.prepare_signing_key or any(expected):
            if expected != (package['sha256'], package['app'], package['version'],
                            target.release_repository, target.tag):
                raise ValueError('Onaylanan Setup veya yayın hedefi değişti.')
        if args.prepare_signing_key:
            from release_preparation_dialog import prepare_signing_choice
            trust = {'profile': args.profile, 'key': args.key}
            prepare_signing_choice(Path(__file__).resolve().parents[2], args.config, package,
                                   trust, args.key_directory, args.selected_key)
            args.profile, args.key = trust['profile'], trust['key']
        data = prepare(args.artifact, args.staging, args.config, args.profile, args.key,
                       checked=checked, progress=progress if args.action == 'draft' else None)
        result = (stage(data, authorized=True, progress=progress) if args.action == 'draft' else
                  publish(data, approval=args.approval, first_release=args.first_release,
                          test_evidence=args.test_evidence, test_signature=args.test_signature,
                          trusted_test_key=args.trusted_test_key,
                          windows_test_override=args.windows_test_override, progress=progress))
        from common_release_final import approval_text
        print('UNIVERSAL_RELEASE_VERIFIED=' + json.dumps({**result, 'approval_text': approval_text(data)}, ensure_ascii=False), flush=True)
        return 0
    except (ValueError, OSError, RuntimeError, KeyError, subprocess.SubprocessError) as exc:
        print('PAKET_HATASI=' + str(exc), flush=True)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
