"""Read-only mathematical key comparison, never installed-updater trust proof."""
import hashlib
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from signing_manager import key_status, load_private, fingerprint


def review(config, app, trusted_public_key, pinned_fingerprint):
    key = serialization.load_pem_public_key(Path(trusted_public_key).read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError('Ed25519 açık anahtarı gerekli')
    digest = hashlib.sha256(key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).hexdigest()
    record = key_status(config, app)
    if not record or digest != pinned_fingerprint or digest != record['fingerprint'] or digest != fingerprint(load_private(record['path'])):
        raise ValueError('Güncelleyici anahtarı uyuşmuyor')
    return {'matches': True, 'fingerprint': digest, 'installed_trust_proven': False, 'release_authorized': False}
