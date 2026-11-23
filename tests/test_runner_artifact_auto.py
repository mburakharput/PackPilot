import unittest
from unittest.mock import patch
from runner_artifact_auto import inspect_latest
from github_sync import REPOSITORIES


class AutoTests(unittest.TestCase):
    def setUp(self):
        registry = patch.dict(REPOSITORIES, {'rundows': 'test-owner/rundows'})
        registry.start()
        self.addCleanup(registry.stop)
        self.sel = {'app': 'rundows', 'repository': REPOSITORIES['rundows'], 'run_id': 10,
                    'artifact_id': 20, 'commit': 'a'*40, 'artifact_name': 'setup',
                    'selected_automatically': True}
        self.out = {'artifact_id':20, 'run_id':10, 'app':'rundows', 'release_eligible':False, 'signed':False, 'independent_digest_verified':False, 'downloaded':True, 'temporary_sources_deleted':True}
        self.calls = []

    def select(self, app, **kwargs):
        self.calls.append(('select', app))
        return self.sel

    def download(self, app, run_id, artifact_id, commit):
        self.calls.append(('download', app, run_id, artifact_id, commit))
        return self.out

    def test_success_is_never_publishable(self):
        result=inspect_latest('rundows',select=self.select,download=self.download)
        self.assertFalse(result['signed'])
        self.assertFalse(result['published'])
        self.assertFalse(result['release_eligible'])
        self.assertEqual(len(self.calls),2)

    def test_wrong_repository_never_downloads(self):
        self.sel['repository'] = 'untrusted/other'
        with self.assertRaises(ValueError): inspect_latest('rundows', select=self.select, download=self.download)
        self.assertEqual(len(self.calls), 1)

    def test_wrong_commit_never_downloads(self):
        with self.assertRaises(ValueError): inspect_latest('rundows', commit='b'*40, select=self.select, download=self.download)
        self.assertEqual(len(self.calls), 1)

    def test_download_cannot_assert_signing_permission(self):
        self.out['signed'] = True
        with self.assertRaises(ValueError): inspect_latest('rundows', select=self.select, download=self.download)

    def test_download_must_match_run(self):
        self.out['run_id'] = 11
        with self.assertRaises(ValueError): inspect_latest('rundows', select=self.select, download=self.download)

    def test_wrong_app_does_not_download(self):
        self.sel['app']='izrota'
        with self.assertRaises(ValueError):inspect_latest('rundows',select=self.select,download=self.download)
        self.assertEqual(len(self.calls),1)

    def test_ambiguous_selection_does_not_download(self):
        self.sel['selected_automatically']=False
        with self.assertRaises(ValueError):inspect_latest('rundows',select=self.select,download=self.download)
        self.assertEqual(len(self.calls),1)

    def test_bad_download_rejected(self):
        self.out['temporary_sources_deleted']=False
        with self.assertRaises(ValueError):inspect_latest('rundows',select=self.select,download=self.download)

    def test_wrong_artifact_rejected(self):
        self.out['artifact_id']=99
        with self.assertRaises(ValueError):inspect_latest('rundows',select=self.select,download=self.download)


if __name__ == '__main__': unittest.main()
