"""Prepare a plan, never execute an installer or mark tests passed."""
import uuid
from build_receipt import verify_receipt
from windows_install_test_gate import CHECKS


def prepare(artifact, receipt):
    normalized = verify_receipt(artifact, receipt)
    if normalized['kind'] != 'windows':
        raise ValueError('Windows paketi gerekli')
    return {'schema': 1, 'session_id': uuid.uuid4().hex, 'platform': 'win32', 'app': normalized['app'],
            'version': normalized['version'], 'artifact_sha256': normalized['sha256'],
            'checks': {name: {'status': 'not_run'} for name in CHECKS}, 'release_authorized': False}
