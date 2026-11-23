import hashlib
import json
import tempfile
import unittest
from unittest.mock import patch
from github_sync import REPOSITORIES
import zipfile
from pathlib import Path
from runner_artifact_verify import inspect_artifact

SHA = 'a'*40

class ArtifactInspectionTests(unittest.TestCase):
    def setUp(self):
        registry = patch.dict(REPOSITORIES, {'rundows': 'test-owner/rundows'})
        registry.start()
        self.addCleanup(registry.stop)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)/'artifact.zip'

    def write(self, files):
        with zipfile.ZipFile(self.path,'w') as z:
            for name, content in files:
                z.writestr(name, content)
        return hashlib.sha256(self.path.read_bytes()).hexdigest()

    def inspect(self, digest):
        return inspect_artifact('rundows', self.path, commit=SHA, expected_sha256=digest,run_id=42)

    def test_valid_candidate_not_publishable(self):
        h=self.write([('setup.exe',b'example')])
        result=self.inspect(h)
        self.assertEqual(result['run_id'],42)
        self.assertFalse(result['release_eligible'])
        self.assertFalse(result['signature_verified'])

    def test_wrong_checksum(self):
        self.write([('setup.exe',b'example')])
        with self.assertRaisesRegex(ValueError,'SHA-256'): self.inspect('0'*64)

    def test_zip_slip(self):
        h=self.write([('../escape',b'x')])
        with self.assertRaisesRegex(ValueError,'ZIP yolu'): self.inspect(h)

    def test_windows_style_traversal(self):
        h=self.write([('..\\escape',b'x')])
        with self.assertRaisesRegex(ValueError,'ZIP yolu'): self.inspect(h)

    def test_duplicate_member(self):
        h=self.write([('A.exe',b'x'),('a.exe',b'y')])
        with self.assertRaisesRegex(ValueError,'Çakışan'): self.inspect(h)

    def test_mismatched_provenance(self):
        h=self.write([('build-provenance.json',json.dumps({'app':'rundows','commit':'b'*40}))])
        result = self.inspect(h)
        self.assertFalse(result['provenance_commit_matches_run'])
        self.assertFalse(result['release_eligible'])
        self.assertEqual(result['provenance_commit'], 'b'*40)

    def test_matching_provenance(self):
        h=self.write([('build-provenance.json',json.dumps({'app':'rundows','commit':SHA}))])
        self.assertTrue(self.inspect(h)['provenance_present'])
        self.assertTrue(self.inspect(h)['provenance_commit_matches_run'])

    def test_bad_run_id(self):
        h=self.write([('setup.exe',b'x')])
        with self.assertRaisesRegex(ValueError,'kimliği'):
            inspect_artifact('rundows',self.path,commit=SHA,expected_sha256=h,run_id=True)

if __name__=='__main__': unittest.main()
