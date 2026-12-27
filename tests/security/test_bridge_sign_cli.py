import unittest
from unittest.mock import patch
import tempfile
import json
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from signing_manager import fingerprint
from bridge_sign_cli import sign_bridge, LEGACY_PUBLIC_KEY_HEX


class BridgeSigningTests(unittest.TestCase):
    def test_authorization_required(self):
        with self.assertRaisesRegex(ValueError, 'onay'):
            sign_bridge('job', 'config', 'old.key')

    def test_legacy_key_constant(self):
        self.assertEqual(len(bytes.fromhex(LEGACY_PUBLIC_KEY_HEX)), 32)

    def test_wrong_legacy_key_does_not_modify_enrollment_or_sign(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            k = Ed25519PrivateKey.generate()
            private = tmp / 'old.key'
            private.write_bytes(k.private_bytes(serialization.Encoding.PEM,
                                             serialization.PrivateFormat.PKCS8,
                                             serialization.NoEncryption()))
            config = tmp / 'signing.json'
            config.write_text(json.dumps({'keys': {'Mizansen': {
                'path': str(tmp / 'new.key'), 'fingerprint': '1'*64}}}))
            before = config.read_bytes()
            with patch('common_job_workspace.validate', return_value=(tmp, {'app':'Mizansen','version':'1.0'})), \
                 patch('common_job_workspace.state', return_value={'steps':{'source':{'ok':1},'test':{'ok':1},'build':{'ok':1}}}), \
                 patch('common_job_sign.execute') as execute:
                # Nonempty fake evidence to satisfy the preflight.
                with self.assertRaisesRegex(ValueError, 'eski Mizansen'):
                    sign_bridge(tmp, config, private, authorized=True)
                execute.assert_not_called()
            self.assertEqual(config.read_bytes(), before)

    def test_non_mizansen_job_rejected(self):
        import common_job_sign  # Ensure module binds real validate before patching.
        with patch('common_job_workspace.validate', side_effect=ValueError('wrong app')):
            with self.assertRaises(ValueError):
                sign_bridge('job','config','old',authorized=True)

if __name__ == '__main__':
    unittest.main()
