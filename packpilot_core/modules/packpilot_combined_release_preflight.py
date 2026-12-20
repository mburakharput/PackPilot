"""r406 preparation: authenticate both release artifacts without publishing.

A self-check-only patch EXE is deliberately NOT marked as an installable update.
This preflight makes the limitation explicit rather than silently advertising it.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from secure_update import no_links
from update_manifest import verify as verify_release_manifest
from packpilot_file_inventory import verify_inventory
from common_updater_compatibility import required_assets


def review_combined_release(*, setup, setup_manifest, setup_signature,
                            file_inventory, file_inventory_signature,
                            trusted_public_key, version, patch_exe=None,
                            patch_manifest=None, patch_signature=None,
                            authenticode_verifier=None):
    """Verify signed assets and report, never upload, publish or install."""
    pub = no_links(trusted_public_key)
    key = serialization.load_pem_public_key(pub.read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError('Yayıncı güven anahtarı Ed25519 olmalı')
    full = verify_release_manifest(setup, setup_manifest, setup_signature,
                                   pub, 'packpilot', version)
    old = verify_inventory(Path(file_inventory).read_bytes(),
                           Path(file_inventory_signature).read_text(encoding='ascii'),
                           pub, setup, version)
    if full['sha256'] != old['setup_sha256']:
        raise ValueError('Dosya envanteri farklı bir Setup ile imzalanmış')
    output = {'schema': 1, 'app_id': 'packpilot', 'version': version,
              'setup_verified': True, 'inventory_verified': True,
              'setup_name': full['name'], 'setup_sha256': full['sha256'],
              'patch_present': False, 'patch_verified': False,
              'patch_installable': False, 'installation_enabled': False,
              'publication_authorized': False}
    supplied = [patch_exe, patch_manifest, patch_signature]
    if not any(x is not None for x in supplied):
        return output
    if not all(x is not None for x in supplied):
        raise ValueError('Yama EXE ve imzalı manifest birlikte verilmelidir')
    exe, manifest, signature = [no_links(p) for p in supplied]
    if any(not p.is_file() for p in (exe, manifest, signature)):
        raise ValueError('Yama yayın varlıkları eksik')
    raw = manifest.read_bytes()
    if len(raw) > 64 * 1024 or len(signature.read_bytes()) != 64:
        raise ValueError('Yama manifesti veya imzası geçersiz')
    key.verify(signature.read_bytes(), raw)
    doc = json.loads(raw)
    expected_fields = {'schema','kind','base_version','version','name','size','sha256',
                       'publisher_thumbprint','publisher_key_sha256',
                       'candidate_manifest_sha256','installation_enabled',
                       'publication_authorized','baseline_disk_verified'}
    if (not isinstance(doc, dict) or set(doc) != expected_fields
            or doc['schema'] != 1 or doc['kind'] != 'packpilot-binary-patch-exe'
            or doc['version'] != version or not isinstance(doc['base_version'], str)
            or doc['installation_enabled'] is not False or doc['publication_authorized'] is not False
            or doc['baseline_disk_verified'] is not False
            or doc['name'] != exe.name or type(doc['size']) is not int
            or doc['size'] != exe.stat().st_size
            or not isinstance(doc['sha256'], str) or not re.fullmatch('[a-f0-9]{64}', doc['sha256'])
            or hashlib.sha256(exe.read_bytes()).hexdigest() != doc['sha256']):
        raise ValueError('Yama EXE doğrulaması veya sürüm kimliği uyuşmuyor')
    key_hash = hashlib.sha256(key.public_bytes(serialization.Encoding.Raw,
                                                serialization.PublicFormat.Raw)).hexdigest()
    if doc['publisher_key_sha256'] != key_hash:
        raise ValueError('Yama EXE farklı imzacıya ait')
    if authenticode_verifier is None:
        raise ValueError('Windows Authenticode doğrulaması olmadan Yama EXE kabul edilemez')
    if authenticode_verifier(exe, doc['publisher_thumbprint']) is not True:
        raise ValueError('Windows Authenticode doğrulaması başarısız')
    output.update(patch_present=True, patch_verified=True,
                  patch_name=doc['name'], patch_sha256=doc['sha256'])
    # Do not promote a verification-only EXE to an installable release asset.
    return output
