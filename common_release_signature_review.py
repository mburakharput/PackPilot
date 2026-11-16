"""Verify exact artifacts against independently supplied trusted public keys."""
from common_release import recheck
from signature_verify import verify_release_artifact
from common_updater_compatibility import check_updater


def review(data, trusted_public_key):
    recheck(data)
    artifact = data['files'][0]
    by_name = {f['name']: f for f in data['files']}
    signature = by_name.get(artifact['name'] + '.sig')
    if data['receipt']['kind'] == 'extension':
        return {'verified': True, 'kind': 'store-package', 'publisher_signature_required': False}
    if signature is None:
        raise ValueError('Paket imzası eksik')
    from pathlib import Path
    checksum = by_name.get(artifact['name'] + '.sha256')
    if checksum is None or Path(checksum['path']).read_text(encoding='utf-8').strip() != artifact['sha256'] + '  ' + artifact['name']:
        raise ValueError('SHA-256 yan dosyasının içeriği paketle uyuşmuyor')
    result = verify_release_artifact(artifact['path'], signature['path'], trusted_public_key, artifact['sha256'])
    if data.get('source_commit') or data.get('source_kind') or data['receipt'].get('source_sha256'):
        from source_provenance import describe
        describe(data['receipt'])
        import json
        import hashlib
        from cryptography.hazmat.primitives import serialization
        name = artifact['name'] + '.signed-receipt.json'
        signed_record, record_signature = by_name.get(name), by_name.get(name + '.sig')
        if not signed_record or not record_signature:
            raise ValueError('Kaynak commit bilgisine bağlı imzalı paket kaydı eksik')
        verify_release_artifact(signed_record['path'], record_signature['path'], trusted_public_key, signed_record['sha256'])
        key = serialization.load_pem_public_key(Path(trusted_public_key).read_bytes())
        fingerprint = hashlib.sha256(key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).hexdigest()
        expected = {**data['receipt'], 'signed': True, 'published': False, 'fingerprint': fingerprint}
        if json.loads(Path(signed_record['path']).read_text(encoding='utf-8')) != expected:
            raise ValueError('İmzalı paket kaydı veya kaynak commit bilgisi uyuşmuyor')
    compatibility = check_updater(data['app'], data['version'], data['tag'], list(by_name))
    if not compatibility.compatible:
        raise ValueError('; '.join(compatibility.reasons))
    manifest_name = next(n for n in compatibility.required_assets if n.endswith('-manifest.json'))
    manifest = by_name[manifest_name]
    from update_manifest import verify
    verify(artifact['path'], manifest['path'], by_name[manifest_name + '.sig']['path'],
           trusted_public_key, data['app'], data['version'])
    return result
