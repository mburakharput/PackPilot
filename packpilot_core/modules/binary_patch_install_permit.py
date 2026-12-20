"""Separate, signed, non-executable authorization document for Windows patching.

Existing patch candidate manifests explicitly deny installation and are never
altered. This document is a prerequisite for a *future* accepted installer;
it is NOT sufficient by itself to perform a live update or publish a release.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from secure_update import no_links
from self_binary_patch_bundle import _canonical, verify_binary_patch_candidate

_SHA = re.compile(r'[0-9a-f]{64}\Z')
_KNOWN = frozenset({'schema', 'kind', 'app_id', 'base_version', 'version',
                    'patch_archive_sha256', 'patch_manifest_sha256',
                    'patch_signature_sha256', 'publisher_public_key_sha256',
                    'authorization', 'publication_authorized'})


def _public_key(public_key_path):
    keyfile = no_links(public_key_path)
    if not keyfile.is_file() or keyfile.stat().st_size > 8192:
        raise ValueError('Güvenilir yayıncı anahtarı geçersiz')
    public = serialization.load_pem_public_key(keyfile.read_bytes())
    if not isinstance(public, Ed25519PublicKey):
        raise ValueError('Ed25519 açık anahtar gerekli')
    keyraw = public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return public, hashlib.sha256(keyraw).hexdigest()


def _candidate(archive, manifest, signature, key_path):
    document = json.loads(manifest)
    original = {}
    for row in document.get('files', []):
        if isinstance(row, dict) and isinstance(row.get('path'), str):
            original[row['path']] = {'sha256': row.get('old_sha256')}
    return verify_binary_patch_candidate(archive=archive, manifest=manifest,
        signature=signature, pinned_public_key=key_path, old_inventory=original)


def create_signed_install_permit(*, archive: bytes, manifest: bytes, signature: bytes,
                                 signing_private_key, pinned_public_key):
    """Return permit bytes+signature; caller must separately store/protect them."""
    candidate = _candidate(archive, manifest, signature, pinned_public_key)
    pub, fingerprint = _public_key(pinned_public_key)
    secret_file = no_links(signing_private_key)
    if not secret_file.is_file() or secret_file.stat().st_size > 16384:
        raise ValueError('İmzalama anahtarı eksik')
    private = serialization.load_pem_private_key(secret_file.read_bytes(), password=None)
    if not isinstance(private, Ed25519PrivateKey):
        raise ValueError('Ed25519 özel anahtar gerekli')
    if private.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw) != pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw):
        raise ValueError('İmza anahtarı güvenilir yayıncıyla eşleşmiyor')
    digest = lambda value: hashlib.sha256(value).hexdigest()
    permit = {'schema': 1, 'kind': 'packpilot-binary-patch-install-permit',
              'app_id': 'packpilot', 'base_version': candidate['base_version'],
              'version': candidate['version'],
              'patch_archive_sha256': digest(archive),
              'patch_manifest_sha256': digest(manifest),
              'patch_signature_sha256': digest(signature),
              'publisher_public_key_sha256': fingerprint,
              'authorization': 'windows-install-candidate-only',
              'publication_authorized': False}
    payload = _canonical(permit)
    signed = private.sign(payload)
    pub.verify(signed, payload)
    return payload, signed


def verify_signed_install_permit(*, permit: bytes, permit_signature: bytes,
                                 archive: bytes, manifest: bytes, signature: bytes,
                                 pinned_public_key):
    """Cryptographic acceptance prerequisite, always returns install_enabled=False."""
    public, keyhash = _public_key(pinned_public_key)
    if (not isinstance(permit, bytes) or len(permit) > 8192 or
            not isinstance(permit_signature, bytes) or len(permit_signature) != 64):
        raise ValueError('Kurulum izin belgesi veya imzası geçersiz')
    public.verify(permit_signature, permit)
    document = json.loads(permit)
    candidate = _candidate(archive, manifest, signature, pinned_public_key)
    digest = lambda value: hashlib.sha256(value).hexdigest()
    if (not isinstance(document, dict) or set(document) != _KNOWN or
            type(document['schema']) is not int or document['schema'] != 1 or
            document['kind'] != 'packpilot-binary-patch-install-permit' or
            document['app_id'] != 'packpilot' or
            document['base_version'] != candidate['base_version'] or
            document['version'] != candidate['version'] or
            document['authorization'] != 'windows-install-candidate-only' or
            document['publication_authorized'] is not False or
            document['publisher_public_key_sha256'] != keyhash or
            document['patch_archive_sha256'] != digest(archive) or
            document['patch_manifest_sha256'] != digest(manifest) or
            document['patch_signature_sha256'] != digest(signature) or
            _canonical(document) != permit):
        raise ValueError('İmzalı kurulum izin belgesi yama adayıyla uyuşmuyor')
    return {'schema': 1, 'app_id': 'packpilot',
            'base_version': candidate['base_version'], 'version': candidate['version'],
            'permit_signature_verified': True, 'installation_enabled': False,
            'windows_install_accepted': False, 'publication_authorized': False}
