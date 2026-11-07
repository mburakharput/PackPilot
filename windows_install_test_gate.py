"""Validate signed independent Windows evidence; local declarations grant no release rights."""
import json
from pathlib import Path
from signature_verify import verify_release_artifact
from build_receipt import sha256

CHECKS = ('install', 'program_files', 'launch', 'upgrade', 'data_preserved', 'uninstall')


def review(artifact, receipt, evidence, signature, trusted_test_key, trusted_publisher_key=None):
    artifact, evidence = Path(artifact), Path(evidence)
    from build_receipt import verify_receipt
    verify_receipt(artifact, receipt)
    verify_release_artifact(evidence, signature, trusted_test_key, sha256(evidence))
    data = json.loads(evidence.read_text(encoding='utf-8'))
    if data.get('schema') != 1 or data.get('platform') != 'win32' or data.get('app') != receipt['app'] or data.get('version') != receipt['version'] or data.get('artifact_sha256') != receipt['sha256']:
        raise ValueError('Windows test kanıtı paketle uyuşmuyor')
    if not data.get('session_id') or not data.get('machine_id'):
        raise ValueError('Bağımsız test oturumu kimliği gerekli')
    if trusted_publisher_key is not None:
        import hashlib
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        key = serialization.load_pem_public_key(Path(trusted_publisher_key).read_bytes())
        if not isinstance(key, Ed25519PublicKey):
            raise ValueError('Ed25519 yayıncı anahtarı gerekli')
        digest = hashlib.sha256(key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).hexdigest()
        if data.get('installed_updater_key_sha256') != digest:
            raise ValueError('Kurulu güncelleyici güven anahtarı test kanıtıyla uyuşmuyor')
    checks = data.get('checks', {})
    if set(checks) != set(CHECKS):
        raise ValueError('Windows testleri eksik')
    for check in checks.values():
        if not isinstance(check, dict) or check.get('status') != 'passed':
            raise ValueError('Başarısız Windows testi')
        name = check.get('file', '')
        if not isinstance(name, str) or not name or Path(name).name != name or '/' in name or '\\' in name:
            raise ValueError('Test kanıtı dosya yolu geçersiz')
        path = evidence.parent / name
        if path.is_symlink() or sha256(path) != check.get('sha256'):
            raise ValueError('Test kanıtı dosyası değişmiş')
    return {'verified': True, 'artifact_sha256': receipt['sha256'], 'session_id': data['session_id']}
