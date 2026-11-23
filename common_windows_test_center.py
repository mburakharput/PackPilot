"""Shared Windows installer test center: plan and verify; never execute installers.

Only separately signed Windows evidence can be marked independently verified.
A local unsigned observation cannot be promoted to a passed installation test.
"""
from pathlib import Path
from build_receipt import verify_receipt
from windows_install_test_gate import CHECKS, review as verify_signed
from windows_install_test_session import prepare as prepare_session

LABELS = {
    'install': 'Temiz kurulum',
    'program_files': 'Kurulum konumu ve dosyalar',
    'launch': 'Uygulama başlatma',
    'upgrade': 'Önceki sürüm üzerine güncelleme',
    'data_preserved': 'Kullanıcı verilerinin korunması',
    'uninstall': 'Kaldırma ve kalıntı kontrolü',
}


def plan(artifact, receipt):
    """Produce an unexecuted checklist bound to the artifact hash."""
    session = prepare_session(artifact, receipt)
    return {**session, 'checklist': [
        {'id': key, 'label': LABELS[key], 'status': 'not_run'} for key in CHECKS
    ], 'independently_verified': False, 'publish_allowed': False}


def verify(artifact, receipt, evidence, signature, trusted_test_key, trusted_publisher_key=None):
    """Verify evidence with existing cryptographic gate (no release authorization)."""
    for path in (artifact, evidence, signature, trusted_test_key):
        if not Path(path).is_file():
            raise ValueError('Gerekli paket veya imzalı kanıt dosyası yok')
    result = verify_signed(artifact, receipt, evidence, signature, trusted_test_key,
                           trusted_publisher_key=trusted_publisher_key)
    if result.get('verified') is not True:
        raise ValueError('Bağımsız Windows test doğrulaması başarısız')
    normalized = verify_receipt(artifact, receipt)
    return {'app': normalized['app'], 'version': normalized['version'],
            'artifact_sha256': result['artifact_sha256'], 'session_id': result['session_id'],
            'checks': {key: 'passed' for key in CHECKS},
            'independently_verified': True, 'release_authorized': False,
            'publish_allowed': False}
