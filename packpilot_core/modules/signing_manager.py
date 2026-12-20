"""Locally configured Ed25519 detached signing; never publishes artifacts.

Trust-on-first-use enrollment requires explicit operator approval in UI. Public
key fingerprint is pinned and checked on every later operation. This does not
replace an independently trusted publisher public key.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from process_file_lock import exclusive_state_lock
from signature_verify import verify_release_artifact, VerificationError


class SigningError(ValueError):
    pass


def _crypto():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    return serialization, Ed25519PrivateKey


def load_private(path: str | Path):
    serialization, Ed25519PrivateKey = _crypto()
    try:
        data = Path(path).read_bytes()
        # Existing desktop publishers store the Ed25519 seed as 64 ASCII hex
        # characters. Accept that format without rewriting or migrating the key.
        if re.fullmatch(rb'[0-9a-fA-F]{64}', data.strip()):
            key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(data.decode('ascii').strip()))
        else:
            key = serialization.load_pem_private_key(data, password=None)
    except (OSError, ValueError, TypeError) as exc:
        raise SigningError('Özel anahtar okunamadı veya şifreli; anahtar içeriği kaydedilmedi') from exc
    if not isinstance(key, Ed25519PrivateKey):
        raise SigningError('Özel anahtar Ed25519 türünde değil')
    return key


def public_pem(key) -> bytes:
    serialization, _ = _crypto()
    return key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)


def fingerprint(key) -> str:
    serialization, _ = _crypto()
    raw = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()


def inspect_key(path: str | Path) -> dict:
    key = load_private(path)
    return {'path': str(Path(path).expanduser().resolve()), 'fingerprint': fingerprint(key), 'public_pem': public_pem(key)}


def _config(path: Path) -> dict:
    if not path.exists():
        return {'keys': {}}
    try:
        config = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise SigningError('İmza ayarları okunamadı') from exc
    if not isinstance(config, dict) or not isinstance(config.get('keys', {}), dict):
        raise SigningError('İmza ayarları geçersiz')
    return config


def key_status(config_path: str | Path, app: str) -> dict | None:
    keys = _config(Path(config_path)).get('keys', {})
    record = keys.get(app)
    if app == 'packpilot' and record is None:
        record = keys.get('package-pilotage')
    if record is None:
        return None
    if not isinstance(record, dict) or not re.fullmatch(r'[0-9a-f]{64}', str(record.get('fingerprint', ''))):
        raise SigningError('Kayıtlı imza ayarı geçersiz')
    return record


def _atomic_write(path: Path, content: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, tmp = tempfile.mkstemp(prefix='.sign-', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'wb') as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def enroll_key(config_path: str | Path, app: str, key_path: str | Path, confirmed_fingerprint: str) -> dict:
    """Called only after user visually confirms the displayed fingerprint."""
    info = inspect_key(key_path)
    if confirmed_fingerprint != info['fingerprint']:
        raise SigningError('Onaylanan açık anahtar parmak izi uyuşmuyor')
    location = Path(config_path)
    with exclusive_state_lock(location):
        cfg = _config(location)
        cfg.setdefault('keys', {})[app] = {'path': info['path'], 'fingerprint': info['fingerprint']}
        _atomic_write(location, (json.dumps(cfg, indent=2, ensure_ascii=False) + '\n').encode('utf-8'))
        if os.name == 'posix':
            os.chmod(location, 0o600)
        return cfg['keys'][app]


def sign_artifact(config_path: str | Path, app: str, artifact: str | Path) -> dict:
    record = key_status(config_path, app)
    if record is None:
        raise SigningError('Önce özel anahtar yolunu tanıtın')
    key = load_private(record['path'])
    if fingerprint(key) != record['fingerprint']:
        raise SigningError('Anahtar parmak izi değişmiş; imzalama durduruldu')
    artifact = Path(artifact)
    if not artifact.is_file() or artifact.is_symlink():
        raise SigningError('Geçerli bir paket dosyası seçin')
    # Ed25519 signs exact raw bytes, not a SHA-256 digest. Avoid keeping both
    # a list of chunks and a joined copy in memory.
    from artifact_message import raw_message
    try:
        with raw_message(artifact) as payload:
            digest = hashlib.sha256(payload)
            signature = key.sign(payload)
            key.public_key().verify(signature, payload)
    except OSError as exc:
        raise SigningError('Paket okunamadı') from exc
    signature_path = artifact.with_name(artifact.name + '.sig')
    sha_path = artifact.with_name(artifact.name + '.sha256')
    _atomic_write(signature_path, signature)
    _atomic_write(sha_path, (digest.hexdigest() + '  ' + artifact.name + '\n').encode('utf-8'))
    return {'signature': str(signature_path), 'sha256_file': str(sha_path), 'sha256': digest.hexdigest(), 'fingerprint': record['fingerprint'], 'status': 'LOCAL_SIGNED_NOT_PUBLISHED'}


def generate_unique_key(config_path: str | Path, app: str, destination: str | Path) -> dict:
    """Generate a distinct Ed25519 key locally; never overwrite existing keys.

    The new public key must be adopted by the application's signed updater
    before a new signing key is used for release distribution.
    """
    if not app or '/' in app or '\\' in app:
        raise SigningError('Geçersiz uygulama kimliği')
    from path_safety import reject_reparse_path
    destination = reject_reparse_path(Path(destination).expanduser().absolute(), allow_missing=True)
    if destination.suffix.lower() != '.key':
        raise SigningError('Özel anahtar .key uzantılı olmalı')
    public_path = destination.with_suffix('.pub.pem')
    if destination.exists() or public_path.exists():
        raise SigningError('Bu konumda anahtar mevcut; üzerine yazılmadı')
    cfg = _config(Path(config_path))
    key = _crypto()[1].generate()
    serialization, _ = _crypto()
    private_bytes = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                      serialization.NoEncryption())
    destination.parent.mkdir(parents=True, exist_ok=True)
    created = []
    try:
        fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        created.append(destination)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(private_bytes)
        fd = os.open(public_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        created.append(public_path)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(public_pem(key))
        new_fp = fingerprint(key)
        for other, record in cfg.get('keys', {}).items():
            if other != app and isinstance(record, dict) and record.get('fingerprint') == new_fp:
                raise SigningError('Başka uygulamayla aynı anahtar kullanılamaz')
        enroll_key(config_path, app, destination, new_fp)
        return {'path': str(destination), 'public_path': str(public_path), 'fingerprint': new_fp,
                'migration_required': True}
    except Exception:
        for path in reversed(created):
            path.unlink(missing_ok=True)
        raise
