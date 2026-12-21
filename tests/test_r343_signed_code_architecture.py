"""Signed code distribution: reproducible, fail-closed offline tests."""
import hashlib
import importlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from signed_code_overlay import (create_code_archive, verify_code_overlay,
                                 install_code_overlay, _CodeFinder)
from runtime_version import installed_runtime_version


class SignedCodeArchitectureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'src'; self.source.mkdir()
        (self.source / 'main.py').write_text('import overlay_sample_test\nVALUE = overlay_sample_test.value\n', encoding='utf-8')
        (self.source / 'overlay_sample_test.py').write_text('value = 99\n', encoding='utf-8')
        (self.source / 'frozen_bootstrap.py').write_text('raise SystemExit(99)\n')
        (self.source / 'signed_code_overlay.py').write_text('raise SystemExit(99)\n')
        self.private = Ed25519PrivateKey.generate()
        self.private_path = self.root / 'secret.pem'
        self.private_path.write_bytes(self.private.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption()))
        pub = self.private.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        (self.root / 'trusted.pub').write_bytes(pub)
        public_raw = self.private.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.policy = self.root / 'update-policy.json'
        self.policy.write_text(json.dumps({'schema':1,'app':'PackPilot',
            'repository':'mburakharput/Software-Releases','public_key':'trusted.pub',
            'key_sha256':hashlib.sha256(public_raw).hexdigest()}))
        self.output = self.root / 'code-updates' / 'active'

    def build(self):
        return create_code_archive(self.source, self.output, self.policy,
                                   self.private_path, runtime_base='1.3.24', version='1.3.25')

    def test_valid_signed_python_bundle_can_override_frozen_importer(self):
        result = self.build()
        self.assertEqual(result['version'], '1.3.25')
        verified, sources = verify_code_overlay(self.root, self.policy, min_version='1.3.24')
        self.assertEqual(set(sources), {'main', 'overlay_sample_test'})
        self.assertNotIn('frozen_bootstrap.py', verified['files'])
        self.assertNotIn('signed_code_overlay.py', verified['files'])
        # The full GUI regression has already imported main; unlike a fresh
        # frozen bootstrap, that is intentionally rejected by the live guard.
        # Remove only this test's module names and restore them afterwards.
        names = ('main', 'overlay_sample_test')
        previous = {name: sys.modules.pop(name) for name in names if name in sys.modules}
        try:
            version = install_code_overlay(self.root, self.policy, min_version='1.3.24')
            self.assertEqual(version, '1.3.25')
            app = importlib.import_module('overlay_sample_test')
            self.assertEqual(app.value, 99)
            self.assertEqual(Path(app.__file__), self.root / 'overlay_sample_test.py')
        finally:
            sys.modules.pop('overlay_sample_test', None)
            sys.meta_path[:] = [i for i in sys.meta_path if not isinstance(i, _CodeFinder)]
            sys.modules.update(previous)

    def test_no_overlay_keeps_original_frozen_baseline(self):
        self.assertIsNone(install_code_overlay(self.root, self.policy, min_version='1.3.24'))

    def test_bad_signature_denied(self):
        self.build()
        (self.output / 'manifest.sig').write_bytes(b'0' * 64)
        with self.assertRaisesRegex(ValueError, 'Ed25519'):
            verify_code_overlay(self.root, self.policy, min_version='1.3.24')

    def test_archive_tampering_denied(self):
        self.build()
        with (self.output / 'code.zip').open('ab') as f: f.write(b'X')
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            verify_code_overlay(self.root, self.policy, min_version='1.3.24')

    def test_tampered_module_detected_even_with_resigned_manifest(self):
        self.build()
        doc = json.loads((self.output / 'manifest.json').read_bytes())
        doc['files']['main.py'] = 'f'*64
        raw = json.dumps(doc, sort_keys=True).encode()
        (self.output / 'manifest.json').write_bytes(raw)
        (self.output / 'manifest.sig').write_bytes(self.private.sign(raw))
        with self.assertRaisesRegex(ValueError, 'özeti'):
            verify_code_overlay(self.root, self.policy, min_version='1.3.24')

    def test_wrong_base_denied(self):
        self.build()
        with self.assertRaisesRegex(ValueError, 'uyumsuz'):
            verify_code_overlay(self.root, self.policy, min_version='1.3.23')

    def test_missing_file_denied(self):
        self.build(); (self.output / 'code.zip').unlink()
        with self.assertRaisesRegex(ValueError, 'eksik'):
            verify_code_overlay(self.root, self.policy, min_version='1.3.24')

    def test_unsafe_source_link_denied(self):
        outside = self.root / 'outside.py'; outside.write_text('value = 1\n')
        (self.source / 'linked.py').symlink_to(outside)
        with self.assertRaises(ValueError): self.build()

    def test_will_not_overwrite_published_bundle(self):
        self.build()
        with self.assertRaisesRegex(ValueError, 'üzerine yazma'):
            self.build()

    def test_active_version_only_from_verified_frozen_bootstrap(self):
        (self.root / 'VERSION.txt').write_text('1.3.24')
        with patch.object(sys, 'frozen', True, create=True):
            with patch.object(sys, '_packpilot_verified_code_version', '1.3.25', create=True):
                self.assertEqual(installed_runtime_version(self.root), '1.3.25')
        self.assertEqual(installed_runtime_version(self.root), '1.3.24')

    def test_real_builder_uses_stable_bootstrap(self):
        root = Path(__file__).resolve().parents[1]
        script = (root / 'tools' / 'build_packpilot_payload.py').read_text(encoding='utf-8')
        self.assertIn("ROOT / 'src' / 'packaging' / 'frozen_bootstrap.py', payload_only=True", script)
        generic = (root / 'packpilot_core/adapters/python_builder.py').read_text(encoding='utf-8')
        self.assertIn("'--hidden-import', 'main'", generic)


if __name__ == '__main__': unittest.main()
