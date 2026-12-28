"""Build the separate helper with the existing compiler, then pin its real signature.

Does not upload, publish, install, or generate a replacement signing key.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True, type=Path)
    args = parser.parse_args()
    from signing_manager import key_status, load_private, public_pem, sign_artifact
    from cryptography.hazmat.primitives import serialization
    from generic_windows_setup import write_version_info
    from build_receipt import sha256, verify_windows_pe
    from signature_verify import verify_release_artifact
    from secure_update import load_policy
    _vp = ROOT / 'metadata' / 'VERSION.txt'
    version = (_vp if _vp.is_file() else ROOT / 'VERSION.txt').read_text(encoding='utf-8').strip()
    record = key_status(args.config, 'packpilot')
    if not record:
        raise ValueError('Kayıtlı Package Pilotage imza anahtarı gerekli')
    key = load_private(record['path'])
    public = ROOT / 'assets' / 'keys' / 'package-pilotage-update.pub'
    if not public.is_file():
        public = ROOT / 'package-pilotage-update.pub'
    if public.read_bytes() != public_pem(key):
        raise ValueError('Kurulum güven kökü kayıtlı imza anahtarıyla uyuşmuyor')
    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    from release_center_profiles import configured_mapping
    from release_repository_identity import resolve_id
    mapping = configured_mapping(Path.home() / '.package-pilotage' / 'release-center.json')
    repository_id = mapping.get('default_repository_id')
    if repository_id is None:
        raise ValueError('Önce Geliştirici Profili üzerinden GitHub yayın deposunu ID ile seçip kaydedin')
    chosen = resolve_id(repository_id)
    if chosen['private']:
        raise ValueError('Güncelleme deposu herkese açık olmalı')
    base = {'schema': 1, 'app': 'PackPilot',
            'repository': chosen['repository'], 'repository_id': repository_id,
            'public_key': public.name, 'key_sha256': hashlib.sha256(raw).hexdigest()}
    work = ROOT / 'local-state' / ('updater-build-' + version)
    if work.exists():
        raise FileExistsError('Bu sürüm için yardımcı derleme alanı mevcut; üzerine yazılmadı')
    work.mkdir(parents=True)
    embedded = work / 'embedded'
    embedded.mkdir()
    (embedded / public.name).write_bytes(public.read_bytes())
    (embedded / 'VERSION.txt').write_text(version, encoding='utf-8')
    (embedded / 'update-policy.json').write_text(json.dumps(base, indent=2), encoding='utf-8')
    destination = ROOT / 'assets' / 'updater'
    destination.mkdir(exist_ok=True)
    target = destination / 'Package-Pilotage-Updater.exe'
    if target.exists():
        raise FileExistsError('Kurulum güncelleyicisi mevcut; üzerine yazılmadı')
    temporary = work / 'temp'
    temporary.mkdir()
    command = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile',
               '--name', target.stem, '--distpath', str(destination), '--workpath', str(work / 'build'),
               '--specpath', str(work), '--icon', str(ROOT / 'assets/packpilot.ico'),
               '--version-file', str(write_version_info(work / 'version.txt', 'Package-Pilotage-Updater',
                    version, 'mburakharput', description='Package Pilotage independent updater'))]
    for filename in (public.name, 'VERSION.txt', 'update-policy.json'):
        command += ['--add-data', str(embedded / filename) + os.pathsep + '.']
    command.append(str(ROOT / 'src' / 'release' / 'independent_updater.py'))
    subprocess.run(command, cwd=ROOT, check=True, env={**os.environ, 'TEMP': str(temporary),
                   'TMP': str(temporary), 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'})
    verify_windows_pe(target)
    signed = sign_artifact(args.config, 'packpilot', target)
    verify_release_artifact(target, signed['signature'], public, sha256(target))
    policy = {**base, 'updater': {'name': target.name, 'signature': target.name + '.sig',
                                 'sha256': sha256(target)}}
    policy_path = ROOT / 'update-policy.json'
    if policy_path.exists():
        raise FileExistsError('Güncelleme güven politikası mevcut; otomatik değiştirilmedi')
    with policy_path.open('x', encoding='utf-8') as stream:
        json.dump(policy, stream, ensure_ascii=False, indent=2)
    load_policy(policy_path)
    print(json.dumps({'helper': target.name, 'sha256': sha256(target),
                      'signature_verified': True, 'fingerprint': base['key_sha256'],
                      'authenticode_claimed': False, 'published': False}, ensure_ascii=False))


if __name__ == '__main__':
    main()
