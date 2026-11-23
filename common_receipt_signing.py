"""Existing-key signing with independent publisher trust verification."""
from pathlib import Path
from common_artifact_receipt import verify
from signing_manager import sign_artifact
from signature_verify import verify_release_artifact
from recovery_storage import write


def sign(path, data, config, trusted_public_key):
    verify(path, data)
    if data['kind'] != 'windows':
        if data['kind'] == 'source-zip':
            raise ValueError('Kaynak ZIP paketi Windows Setup değildir. Önce gerçek EXE/Setup derlemesini ve Windows kabulünü tamamlayın; kaynak ZIP updater manifesti olarak imzalanamaz.')
        raise ValueError('Bu paket türü Windows Setup imza zincirini desteklemiyor')
    from common_updater_compatibility import required_assets
    from update_manifest import manifest_bytes, verify as verify_manifest
    path = Path(path)
    names = required_assets(data['app'], data['version'])
    manifest_path, manifest_signature = path.parent / names[1], path.parent / names[2]
    signed_path = path.with_name(path.name + '.signed-receipt.json')
    outputs = [path.with_name(path.name + '.sig'), path.with_name(path.name + '.sha256'),
               manifest_path, manifest_signature, signed_path, signed_path.with_name(signed_path.name + '.sig')]
    if any(p.exists() or p.is_symlink() for p in outputs):
        raise FileExistsError('İmza çıktısı mevcut; üzerine yazılmadı')
    # Validate trust before producing files, using the registered key's public part.
    from signing_manager import key_status, load_private, public_pem, fingerprint
    from cryptography.hazmat.primitives import serialization
    signing_app = data['app']
    record = key_status(config, signing_app)
    if not record:
        from common_updater_compatibility import _contract
        contract = _contract(signing_app)
        if contract != signing_app:
            record = key_status(config, contract)
            if record:
                signing_app = contract
    if not record:
        raise ValueError('Kayıtlı anahtar yok')
    key = load_private(record['path'])
    trusted = serialization.load_pem_public_key(Path(trusted_public_key).read_bytes())
    actual = serialization.load_pem_public_key(public_pem(key))
    raw = (serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    if fingerprint(key) != record['fingerprint'] or trusted.public_bytes(*raw) != actual.public_bytes(*raw):
        raise ValueError('Bağımsız güvenilir anahtar uyuşmuyor')
    result = sign_artifact(config, signing_app, path)
    verify_release_artifact(path, result['signature'], trusted_public_key, data['sha256'])
    verify(path, data)
    payload = manifest_bytes(path, data['app'], data['version'])
    with manifest_path.open('xb') as stream:
        stream.write(payload)
    with manifest_signature.open('x', encoding='ascii') as stream:
        stream.write(key.sign(payload).hex() + '\n')
    verify_manifest(path, manifest_path, manifest_signature, trusted_public_key, data['app'], data['version'])
    signed = {**data, 'signed': True, 'published': False, 'fingerprint': result['fingerprint']}
    write(signed_path, signed, exclusive=True)
    with signed_path.with_name(signed_path.name + '.sig').open('xb') as stream:
        stream.write(key.sign(signed_path.read_bytes()))
    verify_release_artifact(signed_path, signed_path.with_name(signed_path.name + '.sig'), trusted_public_key,
                            __import__('hashlib').sha256(signed_path.read_bytes()).hexdigest())
    return signed
