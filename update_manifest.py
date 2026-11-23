"""Exact schema-1 manifest contract used by the inspected Windows updaters."""
import json
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from common_updater_compatibility import ASSET_PREFIX, TAG_PREFIX, required_assets
from common_release_layout import layout
from build_receipt import sha256


def manifest_bytes(artifact, app, version):
    artifact = Path(artifact)
    expected = required_assets(app, version)[0]
    if artifact.name != expected:
        raise ValueError('Güncelleyici kurulum dosyası adı uyuşmuyor')
    from common_updater_compatibility import _contract
    contract = _contract(app)
    if contract != 'packpilot':
        layout(app, version)  # Registered third-party identity must still be valid.
    data = {'schema': 1, 'app': ASSET_PREFIX[contract], 'version': version, 'tag': TAG_PREFIX[contract] + version,
            'name': expected, 'size': artifact.stat().st_size, 'sha256': sha256(artifact)}
    return json.dumps(data, indent=2, sort_keys=True).encode('ascii') + b'\n'


def verify(artifact, manifest, signature, trusted_public_key, app, version):
    artifact, manifest, signature = map(Path, (artifact, manifest, signature))
    expected = required_assets(app, version)
    if (artifact.name, manifest.name, signature.name) != expected:
        raise ValueError('Güncelleyici dosya adları uyuşmuyor')
    raw = manifest.read_bytes()
    key = serialization.load_pem_public_key(Path(trusted_public_key).read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise ValueError('Ed25519 güvenilir açık anahtarı gerekli')
    # Published updaters consume an ASCII hex signature, not raw .sig bytes.
    try:
        sig = bytes.fromhex(signature.read_text(encoding='ascii').strip())
    except (ValueError, UnicodeError) as exc:
        raise ValueError('Manifest imzası onaltılık metin olmalı') from exc
    if len(sig) != 64:
        raise ValueError('Manifest imza uzunluğu geçersiz')
    key.verify(sig, raw)
    data = json.loads(raw.decode('utf-8'))
    expected_data = json.loads(manifest_bytes(artifact, app, version))
    if data != expected_data or type(data.get('size')) is not int or type(data.get('schema')) is not int:
        raise ValueError('İmzalı manifest yanlış uygulama, sürüm veya paket bilgisi taşıyor')
    return data
