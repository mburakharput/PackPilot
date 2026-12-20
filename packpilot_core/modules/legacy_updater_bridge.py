"""Produce a *candidate* legacy-compatible signed manifest, never publish it.

Old installed schema-1 PackPilot clients do not understand repository migration
records. They will only see a legacy-named release on their original repository.
The caller must separately stage/verify that release and obtain publish approval.
"""
import hashlib
import json
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from common_release_layout import VERSION
from secure_update import MAX_INSTALLER, load_policy, verify_manifest

LEGACY_APP = 'Package-Pilotage'


def candidate(artifact, version, installed_policy_path, signing_key):
    """Return a verified in-memory manifest/signature; no file or network writes.

    signing_key is an Ed25519PrivateKey selected through the existing trusted
    signing workflow. Passing an untrusted or mismatched key is rejected.
    """
    policy, trusted = load_policy(installed_policy_path)
    if policy['app'] != LEGACY_APP:
        raise ValueError('Eski kurulumun Package-Pilotage politikası gerekli')
    if not isinstance(signing_key, Ed25519PrivateKey):
        raise ValueError('Kayıtlı Ed25519 imza anahtarı gerekli')
    raw_key = trusted.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    derived_key = signing_key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    if derived_key != raw_key:
        raise ValueError('İmza anahtarı eski kurulumun güven köküyle eşleşmiyor')
    if not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError('Geçersiz sürüm')
    artifact = Path(artifact)
    if artifact.is_symlink() or not artifact.is_file() or not artifact.name.startswith('PackPilot-'):
        raise ValueError('Doğrulanmış PackPilot Setup dosyası gerekli')
    if not artifact.name.endswith('-64bit.exe'):
        raise ValueError('Eski güncelleyici için Setup adı geçersiz')
    size = artifact.stat().st_size
    if not 0 < size <= MAX_INSTALLER:
        raise ValueError('Setup boyutu geçersiz')
    expected_name = f'PackPilot-{version}-64bit.exe'
    if artifact.name != expected_name:
        raise ValueError('Setup adı ve sürüm uyuşmuyor')
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    tag = f'{LEGACY_APP}-v{version}'
    name = f'{LEGACY_APP}-{version}-manifest.json'
    payload = (json.dumps({'schema': 1, 'app': LEGACY_APP, 'version': version,
                           'tag': tag, 'name': artifact.name, 'size': size,
                           'sha256': digest}, sort_keys=True, separators=(',', ':')) + '\n').encode('utf-8')
    sig = (signing_key.sign(payload).hex() + '\n').encode('ascii')
    verify_manifest(payload, sig, policy, trusted, '0.0.0')
    return {'repository': policy['repository'], 'repository_id': policy.get('repository_id'),
            'tag': tag, 'manifest_name': name, 'manifest': payload,
            'signature_name': name + '.sig', 'signature': sig,
            'installer': str(artifact), 'authorized_to_publish': False,
            'requires_separate_approval': True}
