"""Technology-neutral source updater signing enrollment bridge.

A missing updater public key may be adopted from an explicitly enrolled local
Ed25519 key, but only in a transient build copy.  Private bytes are never
copied into the project.  This is NOT publisher Authenticode signing.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from zipfile import ZipFile, is_zipfile

from signing_manager import SigningError, key_status, inspect_key, load_private

_HEX = re.compile(r'[0-9a-fA-F]{64}\Z')


def signing_app_id(name: str) -> str:
    """Stable, safe local key registry name; independent of catalog membership."""
    candidate = re.sub(r'[^A-Za-z0-9_-]+', '-', name.strip()).strip('-')
    if not candidate or len(candidate) > 80:
        raise SigningError('Uygulama adı imza anahtarı kimliğine dönüştürülemedi')
    return candidate


def needs_public_key(source: str | Path) -> bool:
    """Read only the source's explicit key declaration; never execute scripts."""
    path = Path(source)
    data = None
    if path.is_dir():
        cfg = path / 'release-config.json'
        if cfg.is_symlink() or not cfg.is_file() or cfg.stat().st_size > 128 * 1024:
            return False
        data = cfg.read_bytes()
    elif path.is_file() and is_zipfile(path):
        with ZipFile(path) as archive:
            names = [name for name in archive.namelist()
                     if name.endswith('/release-config.json') or name == 'release-config.json']
            if len(names) != 1:
                return False
            member = archive.getinfo(names[0])
            if member.file_size > 128 * 1024:
                return False
            data = archive.read(member)
    if data is None:
        return False
    try:
        config = json.loads(data.decode('utf-8-sig'))
    except (UnicodeError, ValueError):
        return False
    if not isinstance(config, dict) or 'signing_public_key' not in config:
        return False
    value = config.get('signing_public_key')
    return not isinstance(value, str) or not _HEX.fullmatch(value) or value == '0'*64


def bound_public_hex(config_path: str | Path, app: str) -> str:
    """Read and verify enrolled local key, returning only public 32-byte hex."""
    record = key_status(config_path, app)
    if record is None:
        raise SigningError('Bu uygulama için onaylı Ed25519 anahtarı bulunamadı')
    info = inspect_key(record['path'])
    if info['fingerprint'] != record['fingerprint']:
        raise SigningError('Kayıtlı Ed25519 anahtar parmak izi uyuşmuyor')
    key = load_private(record['path'])
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    return key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()


def bind_public_key(source: Path, config_path: str | Path, app: str) -> bool:
    """Inject verified public material ONLY into the owned staging source.

    A nonempty but different source key is an immutable updater trust anchor:
    fail closed; never rotate it, even with a newly created private key.
    """
    cfg = source / 'release-config.json'
    if not cfg.is_file() or cfg.is_symlink() or cfg.stat().st_size > 128 * 1024:
        return False
    raw = cfg.read_bytes()
    try:
        data = json.loads(raw.decode('utf-8-sig'))
    except (ValueError, UnicodeError) as exc:
        raise SigningError('Kaynak yayın yapılandırması JSON biçiminde değil') from exc
    if not isinstance(data, dict) or 'signing_public_key' not in data:
        return False
    expected = bound_public_hex(config_path, app)
    current = data['signing_public_key']
    if isinstance(current, str) and _HEX.fullmatch(current) and current != '0'*64:
        if current.lower() != expected:
            raise SigningError('Kaynakta mevcut güncelleyici açık anahtarı farklı; otomatik anahtar geçişi yasak')
        return False
    data['signing_public_key'] = expected
    # Only a transient copy may be written; caller owns the staged project.
    cfg.write_bytes((json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf-8'))
    return True
