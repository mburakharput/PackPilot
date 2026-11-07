"""Read public keys only. Finding a key does not prove updater trust."""
from pathlib import Path
import hashlib
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def inventory(directory):
    directory = Path(directory).resolve()
    records = []
    for path in directory.rglob('*.pem'):
        if path.is_symlink() or not path.resolve().is_relative_to(directory) or path.stat().st_size > 16384:
            continue
        try:
            key = serialization.load_pem_public_key(path.read_bytes())
        except (ValueError, TypeError):
            continue
        if isinstance(key, Ed25519PublicKey):
            raw = key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
            records.append({'file': str(path.relative_to(directory)), 'fingerprint': hashlib.sha256(raw).hexdigest()})
    return {'keys': records, 'installed_trust_proven': False}
