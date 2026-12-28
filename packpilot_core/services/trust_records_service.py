"""Read-only central inventory for per-application release trust records and
safe Ed25519 manifest-key rotation helpers.

Never exposes private key material, never auto-enrolls trust, and never replaces
an existing trusted public key without an explicit schema-2 signed rotation.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from packpilot_core.errors import SecurityError
from packpilot_core.services import key_rotation_service


def _read_json(path: Path, *, max_bytes: int = 128 * 1024) -> dict[str, Any]:
    if not path.is_file() or path.is_symlink() or path.stat().st_size > max_bytes:
        raise ValueError('Dosya bulunamadı veya boyut sınırını aşıyor.')
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict):
        raise ValueError('JSON nesnesi bekleniyor.')
    return data


def _public_key_fingerprint(path: Path) -> str:
    if not path.is_file() or path.is_symlink() or path.stat().st_size > 16384:
        return ''
    try:
        key = serialization.load_pem_public_key(path.read_bytes())
    except (OSError, ValueError, TypeError):
        return ''
    if not isinstance(key, Ed25519PublicKey):
        return ''
    raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()


def _resolve_profile_and_key(app_id: str, config: dict[str, Any], settings_path: Path | None) -> tuple[Path | None, Path | None]:
    saved = (config.get('release_trust_files') or {}).get(app_id)
    if isinstance(saved, dict):
        prof = saved.get('profile')
        key = saved.get('key')
        if isinstance(prof, str) and isinstance(key, str) and prof and key:
            return Path(prof), Path(key)
    if settings_path is not None:
        local = Path(settings_path).parent / '.package-pilotage' / 'release-trust' / app_id
        prof_path = local / 'release-profile.json'
        key_path = local / 'publisher-public.pem'
        if prof_path.is_file() or key_path.is_file():
            return (prof_path if prof_path.is_file() else None, key_path if key_path.is_file() else None)
    return None, None


def _signing_key_state(settings_path: Path | None, app_id: str, expected_fp: str) -> str:
    if settings_path is None or not Path(settings_path).is_file():
        return 'Eksik'
    try:
        from signing_manager import _config
        keys = _config(Path(settings_path)).get('keys', {})
        entry = keys.get(app_id) if isinstance(keys, dict) else None
    except Exception:
        return 'Okunamadı'
    if not isinstance(entry, dict):
        return 'Eksik'
    registered_fp = str(entry.get('fingerprint') or '').strip().lower()
    if expected_fp and registered_fp and registered_fp != expected_fp.lower():
        return 'Uyumsuz'
    return 'Hazır' if registered_fp else 'Eksik'


def _policy_info(root: Path, app_id: str, config: dict[str, Any]) -> tuple[Path | None, int, str]:
    saved = (config.get('release_trust_files') or {}).get(app_id)
    policy_path: Path | None = None
    if isinstance(saved, dict) and isinstance(saved.get('policy'), str) and saved['policy'].strip():
        candidate = Path(saved['policy'].strip())
        if candidate.is_file():
            policy_path = candidate
    if policy_path is None and app_id in ('packpilot', 'package-pilotage'):
        candidate = root / 'update-policy.json'
        if candidate.is_file():
            policy_path = candidate
    if policy_path is None:
        return None, 0, ''
    try:
        data = _read_json(policy_path)
        rotations = data.get('manifest_rotations') or []
        count = len(rotations) if isinstance(rotations, list) else 0
        fp = key_rotation_service.active_fingerprint(policy_path)
        return policy_path, count, fp
    except Exception:
        return policy_path, 0, ''


def list_trust_records(
    root: str | Path,
    config: dict[str, Any] | None,
    signing_settings: str | Path | None,
    projects: dict[str, dict[str, Any]] | list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Return a sorted, display-ready inventory of trust records across apps."""
    root_path = Path(root)
    cfg = config if isinstance(config, dict) else {}
    settings_path = Path(signing_settings) if signing_settings is not None else None

    project_map: dict[str, dict[str, Any]] = {}
    if isinstance(projects, dict):
        for app_id, meta in projects.items():
            if isinstance(meta, dict):
                project_map[str(app_id)] = meta
    elif isinstance(projects, list):
        for meta in projects:
            if isinstance(meta, dict) and meta.get('id'):
                project_map[str(meta['id'])] = meta

    trust_files = cfg.get('release_trust_files') or {}
    app_ids = set(project_map)
    if isinstance(trust_files, dict):
        app_ids.update(str(k) for k in trust_files if str(k).strip())
    if settings_path is not None:
        trust_dir = settings_path.parent / '.package-pilotage' / 'release-trust'
        if trust_dir.is_dir():
            for child in trust_dir.iterdir():
                if child.is_dir() and not child.is_symlink():
                    app_ids.add(child.name)

    records: list[dict[str, Any]] = []
    for app_id in sorted(app_ids):
        meta = project_map.get(app_id, {})
        name = str(meta.get('name') or app_id).strip()
        repository = str(meta.get('repository') or '').strip()
        profile_path, key_path = _resolve_profile_and_key(app_id, cfg, settings_path)
        policy_path, rotation_count, policy_fp = _policy_info(root_path, app_id, cfg)

        profile_fp = ''
        key_fp = _public_key_fingerprint(key_path) if key_path is not None else ''
        profile_valid = False
        error = ''

        if profile_path is not None and profile_path.is_file():
            try:
                profile_data = _read_json(profile_path)
                app_block = (profile_data.get('applications') or {}).get(app_id, profile_data)
                if isinstance(app_block, dict):
                    profile_fp = str(app_block.get('trusted_fingerprint') or '').strip().lower()
                profile_valid = bool(profile_fp)
                if not profile_valid:
                    error = 'Güven profilinde trusted_fingerprint alanı eksik.'
            except (OSError, ValueError) as exc:
                error = str(exc)

        effective_fp = profile_fp or key_fp or policy_fp
        private_state = _signing_key_state(settings_path, app_id, effective_fp)

        if profile_path is None and key_path is None:
            status = 'Güven Kaydı Yok'
        elif error or not profile_valid:
            status = 'Geçersiz Kayıt'
        elif key_fp and profile_fp and key_fp != profile_fp:
            status = 'Uyumsuz'
        elif private_state == 'Uyumsuz':
            status = 'Uyumsuz'
        elif private_state == 'Hazır':
            status = 'Eşleşti'
        else:
            status = 'Anahtar Eksik'

        records.append({
            'app_id': app_id,
            'name': name,
            'repository': repository,
            'status': status,
            'profile_path': str(profile_path) if profile_path else '',
            'public_key_path': str(key_path) if key_path else '',
            'fingerprint': effective_fp,
            'private_key_status': private_state,
            'policy_path': str(policy_path) if policy_path else '',
            'rotation_count': rotation_count,
            'error': error,
        })
    return records


def summarize_trust_records(records: list[dict[str, Any]]) -> dict[str, int]:
    return {
        'total': len(records),
        'matched': sum(1 for r in records if r['status'] == 'Eşleşti'),
        'missing_trust': sum(1 for r in records if r['status'] == 'Güven Kaydı Yok'),
        'missing_key': sum(1 for r in records if r['status'] == 'Anahtar Eksik'),
        'mismatch': sum(1 for r in records if r['status'] in ('Uyumsuz', 'Geçersiz Kayıt')),
    }


def preview_key_rotation(policy_path: str | Path, document_path: str | Path, installed_version: str) -> dict[str, Any]:
    """Read-only preview of a signed schema-2 Ed25519 key rotation document."""
    doc = key_rotation_service.load_document(document_path)
    info = key_rotation_service.preview(policy_path, doc, installed_version=installed_version)
    return {
        'info': info,
        'summary': key_rotation_service.format_preview(info),
        'document': doc,
    }


def apply_key_rotation(
    policy_path: str | Path,
    document_path: str | Path,
    installed_version: str,
    *,
    approved: bool,
) -> dict[str, Any]:
    """Apply a verified schema-2 rotation only after explicit operator approval."""
    if approved is not True:
        raise SecurityError('Anahtar geçişi için açık kullanıcı onayı gerekli.')
    doc = key_rotation_service.load_document(document_path)
    return key_rotation_service.apply(policy_path, doc, installed_version=installed_version, approved=True)
