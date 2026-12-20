"""User-approved Ed25519 manifest-key rotation for the installed update policy.

Trust is only extended by a document signed by the currently trusted key. Nothing
here fetches keys from GitHub or enrolls trust automatically.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization

import secure_update as su
from packpilot_core.errors import SecurityError

MAX_DOCUMENT = 64 * 1024


def load_document(path) -> dict[str, Any]:
    target = Path(path).expanduser().absolute()
    from packpilot_core.modules.path_safety import reject_reparse_path
    reject_reparse_path(target)
    if not target.is_file() or target.stat().st_size > MAX_DOCUMENT:
        raise SecurityError('Rotasyon belgesi bulunamadı veya çok büyük.')
    try:
        document = json.loads(target.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise SecurityError('Rotasyon belgesi okunamadı.') from exc
    if not isinstance(document, dict):
        raise SecurityError('Rotasyon belgesi geçersiz.')
    return document


def active_fingerprint(policy_path) -> str:
    policy, key = su.load_policy(Path(policy_path))
    raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()


def preview(policy_path, document, *, installed_version: str) -> dict[str, Any]:
    """Read-only validation. Returns what the user is asked to approve; raises on any violation."""
    path = Path(policy_path)
    policy, _ = su.load_policy(path)
    payload = document.get('payload') if isinstance(document, dict) else None
    if not isinstance(payload, dict) or payload.get('schema') != 2:
        raise SecurityError('Yalnız sıralı (şema 2) rotasyon belgeleri kabul edilir.')
    candidate = dict(policy, manifest_rotations=[*policy.get('manifest_rotations', []), document])
    root = serialization.load_pem_public_key(su.no_links(path.parent / policy['public_key']).read_bytes())
    try:
        su._manifest_key(candidate, root)
        if su.version_tuple(payload['bridge_version']) != su.version_tuple(installed_version, installed=True):
            raise ValueError('Geçiş yalnız imzalanmış köprü sürümünde yapılabilir')
    except SecurityError:
        raise
    except (ValueError, KeyError) as exc:
        raise SecurityError('Anahtar rotasyonu reddedildi: ' + str(exc)) from exc
    return {'app': payload['app_id'], 'old_fingerprint': payload['old_fingerprint'],
            'new_fingerprint': payload['new_fingerprint'], 'sequence': payload['sequence'],
            'bridge_version': payload['bridge_version'], 'rotated_at': payload['rotated_at']}


def apply(policy_path, document, *, installed_version: str, approved: bool) -> dict[str, Any]:
    """Append the rotation atomically after explicit approval; the policy is unchanged on failure."""
    if approved is not True:
        raise SecurityError('Anahtar geçişi için açık kullanıcı onayı gerekli.')
    info = preview(policy_path, document, installed_version=installed_version)
    try:
        su.approve_manifest_rotation(Path(policy_path), document, installed_version=installed_version, approved=True)
    except ValueError as exc:
        raise SecurityError('Anahtar rotasyonu uygulanamadı: ' + str(exc)) from exc
    return info


def format_preview(info: dict[str, Any]) -> str:
    return ('Uygulama: {app}\nEski anahtar parmak izi: {old_fingerprint}\nYeni anahtar parmak izi: {new_fingerprint}\n'
            'Sıra: {sequence}\nKöprü sürümü: {bridge_version}\nTarih: {rotated_at}').format(**info)
