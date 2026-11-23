"""r401 shared, local-only binary patch EXE production plan.

The same explicit plan may be used by Automatic, Expert and Publishing views.
No release upload, installation, or signing policy bypass is supported.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from binary_patch_exe_runtime import verify_embedded_binary_candidate
from secure_update import no_links

_FIELDS = ('candidate_zip', 'candidate_manifest', 'candidate_signature',
           'pinned_public_key', 'signing_private_key', 'output_dir', 'publisher_thumbprint')


def read_build_plan(path):
    """Inspect explicit user-selected inputs. Never build or contact GitHub."""
    plan_path = no_links(path)
    if not plan_path.is_file() or plan_path.stat().st_size > 32_768:
        raise ValueError('Yama üretim planı eksik veya çok büyük')
    doc = json.loads(plan_path.read_text(encoding='utf-8'))
    if not isinstance(doc, dict) or set(doc) != set(_FIELDS) | {'schema', 'kind', 'app_id'}:
        raise ValueError('Plan alanları doğrulanamadı')
    if doc['schema'] != 1 or doc['kind'] != 'packpilot-local-binary-exe-build' or doc['app_id'] != 'packpilot':
        raise ValueError('Plan PackPilot kimliğine ait değil')
    thumb = doc['publisher_thumbprint']
    if not isinstance(thumb, str) or re.fullmatch('[A-Fa-f0-9]{40}', thumb) is None:
        raise ValueError('Authenticode parmak izi geçersiz')
    values = {}
    for field in _FIELDS[:-1]:
        value = doc[field]
        if not isinstance(value, str) or not value.strip() or '\x00' in value:
            raise ValueError('Plan dosya yolu geçersiz: ' + field)
        values[field] = no_links(value)
    values['publisher_thumbprint'] = thumb.upper()
    out = values['output_dir']
    if not out.is_dir():
        raise ValueError('Çıktı klasörü önceden oluşturulmalı')
    for field in _FIELDS[:-2]:
        p = values[field]
        if not p.is_file() or out == p.parent or out in p.parents:
            raise ValueError('Plan girdisi eksik ya da çıktı klasöründe: ' + field)
    secret, pub = values['signing_private_key'], values['pinned_public_key']
    if secret.stat().st_size > 16_384 or pub.stat().st_size > 8_192:
        raise ValueError('Anahtar boyutu sınırı aşıldı')
    public = serialization.load_pem_public_key(pub.read_bytes())
    private = serialization.load_pem_private_key(secret.read_bytes(), password=None)
    if not isinstance(public, Ed25519PublicKey) or not isinstance(private, Ed25519PrivateKey):
        raise ValueError('Ed25519 anahtarı gerekli')
    enc = serialization.Encoding.Raw
    form = serialization.PublicFormat.Raw
    if private.public_key().public_bytes(enc, form) != public.public_bytes(enc, form):
        raise ValueError('İmza anahtarları farklı')
    # Validate the actual signed candidate under the selected pinned key.
    from self_binary_patch_bundle import verify_binary_patch_candidate
    import hashlib
    key_hash = hashlib.sha256(public.public_bytes(enc, form)).hexdigest()
    payload = values['candidate_manifest'].read_bytes()
    manifest = json.loads(payload)
    if not isinstance(manifest, dict) or manifest.get('kind') != 'packpilot-binary-patch-candidate':
        raise ValueError('İkili yama adayı değil')
    rows = manifest.get('files')
    if not isinstance(rows, list) or not rows:
        raise ValueError('Yama dosyaları eksik')
    old = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get('path'), str) or row['path'] in old:
            raise ValueError('Geçersiz yama dosya listesi')
        old[row['path']] = {'sha256': row.get('old_sha256')}
    report = verify_binary_patch_candidate(
        archive=values['candidate_zip'].read_bytes(), manifest=payload,
        signature=values['candidate_signature'].read_bytes(),
        pinned_public_key=pub, old_inventory=old)
    return values, {'app_id': 'packpilot', 'base_version': report['base_version'],
                    'version': report['version'], 'file_count': report['file_count'],
                    'publisher_key_sha256': key_hash, 'installation_enabled': False,
                    'publication_authorized': False, 'baseline_disk_verified': False}


def run_local_build(plan_path):
    """Explicitly invoked local build; no fallback to Setup or release operations."""
    values, report = read_build_plan(plan_path)
    from binary_patch_exe_builder import build_binary_patch_exe
    results = build_binary_patch_exe(**values)
    return {**report, 'files': [str(path) for path in results]}
