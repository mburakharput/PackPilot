import hashlib
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path
from github_sync import REPOSITORIES
from release_candidate import prepare_release_candidate


class ReleaseCandidateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = 'test-release-app'
        registry = patch.dict(REPOSITORIES, {self.app: 'test-owner/test-release-app'})
        registry.start()
        self.addCleanup(registry.stop)
        self.file = Path(self.tmp.name) / 'candidate.exe'
        self.file.write_bytes(b'candidate bytes')
        self.sha = hashlib.sha256(self.file.read_bytes()).hexdigest()
        self.commit = 'a' * 40
        self.proof = dict(app=self.app, repository=REPOSITORIES[self.app], commit=self.commit, run_id=42,
                          tests_passed=True, approved_workflow=True, trusted_commit=True,
                          runner_isolated=True, smoke_passed=True)

    def check(self, **changes):
        args=dict(app=self.app, artifact_path=self.file, commit=self.commit, run_id=42,
                  independent_sha256=self.sha, attestation=self.proof, signature_key_fingerprint='b'*64)
        args.update(changes)
        return prepare_release_candidate(**args)

    def test_success_remains_unpublished_unsigned(self):
        result=self.check()
        self.assertTrue(result['candidate_validated'])
        self.assertFalse(result['signed'])
        self.assertFalse(result['release_eligible'])
        self.assertFalse(result['signing_allowed_automatically'])

    def test_digest_mismatch(self):
        with self.assertRaises(ValueError): self.check(independent_sha256='0'*64)

    def test_wrong_commit_proof(self):
        with self.assertRaises(ValueError): self.check(attestation={**self.proof,'commit':'f'*40})

    def test_missing_smoke(self):
        with self.assertRaises(ValueError): self.check(attestation={**self.proof,'smoke_passed':False})

    def test_wrong_repo(self):
        with self.assertRaises(ValueError): self.check(attestation={**self.proof,'repository':'other/repo'})

    def test_reject_symlink(self):
        link=Path(self.tmp.name)/'link.exe'
        link.symlink_to(self.file)
        with self.assertRaises(ValueError): self.check(artifact_path=link)

    def test_reject_unexpected_extension(self):
        p=Path(self.tmp.name)/'candidate.key'
        p.write_bytes(self.file.read_bytes())
        with self.assertRaises(ValueError): self.check(artifact_path=p)

if __name__=='__main__': unittest.main()
