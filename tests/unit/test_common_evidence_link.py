import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from common_job_workspace import create, state
from unittest.mock import patch
import project_registry
import github_sync
from common_evidence_link import link_review


class LinkReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        registry = root / 'projects.json'
        project_registry.save_project(registry, {
            'id': 'mizansen', 'name': 'Mizansen',
            'repository': 'test-owner/mizansen',
            'kind': 'windows', 'source_type': 'github', 'enabled': True,
        })
        registry_patch = patch.object(project_registry, 'registry_path', return_value=registry)
        github_patch = patch.object(github_sync, 'registry_path', return_value=registry)
        registry_patch.start(); github_patch.start()
        self.addCleanup(registry_patch.stop)
        self.addCleanup(github_patch.stop)
        self.job = create(root / 'Jobs', 'mizansen', '2026.11.02.1')
        self.review = root / 'review'
        self.review.mkdir()
        self.name = 'Mizansen-2026.11.02.1-Setup-x64.exe'
        self.body = b'install-bytes'
        (self.review / self.name).write_bytes(self.body)
        self.digest = hashlib.sha256(self.body).hexdigest()
        self.archive_digest = 'a' * 64
        self.item = {'app': 'mizansen', 'version': '2026.11.02.1', 'installer': self.name,
                     'installer_sha256': self.digest, 'archive_sha256': self.archive_digest,
                     'run_id': 66, 'source_commit': 'b' * 40,
                     'setup_integrity_verified': True,
                     'independent_build_attestation_verified': False}
        self.index = {'app': 'mizansen', 'version': '2026.11.02.1',
                      'package_sha256': self.digest, 'artifact_sha256': self.archive_digest,
                      'run_id': 66, 'source_commit': 'b' * 40,
                      'package_integrity_verified': True, 'source_verified': True,
                      'managed_job_evidence_created': False}
        self.save()

    def save(self):
        (self.review / 'setup-review.json').write_text(json.dumps(self.item))
        (self.review / 'evidence-index.json').write_text(json.dumps(self.index))

    def test_links_but_does_not_promote_release_steps(self):
        result = link_review(self.job, self.review)
        self.assertFalse(result['release_eligible'])
        self.assertFalse(result['managed_job_build_verified'])
        self.assertEqual(state(self.job)['steps'], {})
        self.assertTrue((self.job / 'review-evidence' / 'review-link.json').is_file())

    def test_rejects_tampered_setup(self):
        (self.review / self.name).write_bytes(b'changed')
        with self.assertRaises(ValueError): link_review(self.job, self.review)

    def test_rejects_other_app_and_version(self):
        for value in ('other', 'mizansen'):
            self.item['app'] = value
            self.item['version'] = '1.0' if value == 'mizansen' else '2026.11.02.1'
            self.save()
            with self.assertRaises(ValueError): link_review(self.job, self.review)

    def test_rejects_mismatched_archive(self):
        self.index['artifact_sha256'] = 'c' * 64
        self.save()
        with self.assertRaises(ValueError): link_review(self.job, self.review)

    def test_rejects_unverified_source(self):
        self.index['source_verified'] = False
        self.save()
        with self.assertRaises(ValueError): link_review(self.job, self.review)

    def test_rejects_duplicate_link(self):
        link_review(self.job, self.review)
        with self.assertRaises(ValueError): link_review(self.job, self.review)

    def test_rejects_symlink_source(self):
        link = self.review.parent / 'alias'
        link.symlink_to(self.review, target_is_directory=True)
        with self.assertRaises(ValueError): link_review(self.job, link)


if __name__ == '__main__':
    unittest.main()
