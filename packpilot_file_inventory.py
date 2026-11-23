"""r396: Ed25519 signed, Setup-bound, read-only frozen-file inventory.

This is an optional Release sidecar, not a replacement for schema-1 updater
manifests, and does not authorize installing the listed files.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from common_updater_compatibility import required_assets
from self_update_planner import _inventory
from signing_manager import load_private

MAX_ENTRIES = 30000
MAX_MANIFEST_BYTES = 4 * 1024 * 1024
HEX = re.compile(r'[0-9a-f]{64}\Z')


def sidecar_names(version: str):
    required_assets('packpilot', version)
    return (f'PackPilot-{version}-files.json', f'PackPilot-{version}-files.json.sig')


def _bytes(doc: dict) -> bytes:
    return (json.dumps(doc, sort_keys=True, indent=2, ensure_ascii=True) + '\n').encode('ascii')


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def create_inventory(snapshot: str | Path, setup: str | Path, version: str) -> bytes:
    """Build the unsigned deterministic payload from independently built files."""
    expected_setup = required_assets('packpilot', version)[0]
    setup = Path(setup)
    if setup.name != expected_setup or not setup.is_file() or setup.is_symlink():
        raise ValueError('Setup dosyası bulunamadı veya adı uyuşmuyor')
    inventory = _inventory(snapshot)
    if not inventory or len(inventory) > MAX_ENTRIES:
        raise ValueError('Kurulum dosya envanteri boş veya çok büyük')
    files = [{'path': name, 'size': data['size'], 'sha256': data['sha256']}
             for name, data in sorted(inventory.items(), key=lambda it: (it[0].casefold(), it[0]))]
    result = _bytes({'schema': 'packpilot-signed-files-v1', 'app': 'PackPilot',
                     'tag': f'PackPilot-v{version}', 'version': version,
                     'setup_name': expected_setup, 'setup_size': setup.stat().st_size,
                     'setup_sha256': _sha(setup), 'files': files})
    if len(result) > MAX_MANIFEST_BYTES:
        raise ValueError('Kurulum dosya envanteri çok büyük')
    return result


def sign_inventory(raw: bytes, private_key_path: str | Path, trusted_public_key: str | Path) -> str:
    """Only the existing approved signing key may sign the optional sidecar."""
    key = load_private(private_key_path)
    pinned = serialization.load_pem_public_key(Path(trusted_public_key).read_bytes())
    if not isinstance(pinned, Ed25519PublicKey) or (key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw) != pinned.public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)):
        raise ValueError('İmza anahtarı PackPilot güvenilir anahtarıyla eşleşmiyor')
    # Validate payload before signing; signer is not a means to accept arbitrary JSON.
    _verify_shape(raw)
    return key.sign(raw).hex() + '\n'


def _verify_shape(raw: bytes) -> dict:
    if not isinstance(raw, bytes) or len(raw) > MAX_MANIFEST_BYTES:
        raise ValueError('Envanter içeriği geçersiz')
    try:
        doc = json.loads(raw.decode('ascii'))
    except (ValueError, UnicodeError) as exc:
        raise ValueError('Envanter JSON geçersiz') from exc
    fields = {'schema', 'app', 'tag', 'version', 'setup_name', 'setup_size', 'setup_sha256', 'files'}
    if not isinstance(doc, dict) or set(doc) != fields or doc['schema'] != 'packpilot-signed-files-v1' or doc['app'] != 'PackPilot':
        raise ValueError('Envanter kimliği/şeması geçersiz')
    version = doc['version']
    if (not isinstance(version, str) or doc['tag'] != 'PackPilot-v' + version
            or doc['setup_name'] != required_assets('packpilot', version)[0]
            or type(doc['setup_size']) is not int or doc['setup_size'] < 0
            or not isinstance(doc['setup_sha256'], str) or not HEX.fullmatch(doc['setup_sha256'])):
        raise ValueError('Setup kimliği veya özeti geçersiz')
    files = doc['files']
    if not isinstance(files, list) or not 1 <= len(files) <= MAX_ENTRIES:
        raise ValueError('Envanter dosya sayısı geçersiz')
    seen = set()
    from delta_update import safe_relative_path
    for record in files:
        if not isinstance(record, dict) or set(record) != {'path', 'sha256', 'size'}:
            raise ValueError('Envanter dosya kaydı geçersiz')
        path = safe_relative_path(record['path'])
        if path.casefold() in seen:
            raise ValueError('Envanter Windows dosya yolu çakışması')
        seen.add(path.casefold())
        if type(record['size']) is not int or record['size'] < 0 or not isinstance(record['sha256'], str) or not HEX.fullmatch(record['sha256']):
            raise ValueError('Envanter dosya özeti veya boyutu geçersiz')
    if raw != _bytes(doc):
        raise ValueError('Envanter kanonik JSON biçimine uymuyor')
    return doc


def verify_inventory(raw: bytes, signature_hex: str, trusted_public_key: str | Path,
                     setup: str | Path, version: str, *, snapshot: str | Path | None = None) -> dict:
    """Signature and Setup binding are required; snapshot verification optional."""
    key = serialization.load_pem_public_key(Path(trusted_public_key).read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError('Ed25519 güvenilir anahtarı gerekli')
    try:
        signature = bytes.fromhex(signature_hex.strip())
    except (ValueError, AttributeError) as exc:
        raise ValueError('Envanter imzası bozuk') from exc
    if len(signature) != 64:
        raise ValueError('Envanter imza uzunluğu geçersiz')
    key.verify(signature, raw)
    doc = _verify_shape(raw)
    setup = Path(setup)
    if (doc['version'] != version or setup.name != doc['setup_name']
            or not setup.is_file() or setup.is_symlink()
            or setup.stat().st_size != doc['setup_size'] or _sha(setup) != doc['setup_sha256']):
        raise ValueError('İmzalı envanter Setup dosyasıyla uyuşmuyor')
    if snapshot is not None:
        actual = _inventory(snapshot)
        expected = {f['path']: {'sha256': f['sha256'], 'size': f['size']} for f in doc['files']}
        if actual != expected:
            raise ValueError('İmzalı envanter kurulum dosyalarıyla uyuşmuyor')
    return {'schema': doc['schema'], 'app': doc['app'], 'version': version,
            'tag': doc['tag'], 'setup_sha256': doc['setup_sha256'],
            'files': doc['files'], 'signature_verified': True,
            'snapshot_verified': snapshot is not None,
            'install_authorized': False, 'publish_authorized': False}
