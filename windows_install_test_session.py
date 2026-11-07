"""Prepare a plan, never execute an installer or mark tests passed."""
import uuid
from build_receipt import verify_receipt
from windows_install_test_gate import CHECKS


def prepare(artifact, receipt):
    verify_receipt(artifact, receipt)
    if receipt['kind'] != 'windows':
        raise ValueError('Windows paketi gerekli')
    return {'schema': 1, 'session_id': uuid.uuid4().hex, 'platform': 'win32', 'app': receipt['app'],
            'version': receipt['version'], 'artifact_sha256': receipt['sha256'],
            'checks': {name: {'status': 'not_run'} for name in CHECKS}, 'release_authorized': False}
