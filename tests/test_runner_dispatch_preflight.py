import pytest
import unittest
from runner_dispatch_preflight import check_dispatch_readiness
from github_sync import REPOSITORIES

APP = 'gh-test-owner-test-app'


@pytest.fixture(autouse=True)
def example_repository(monkeypatch):
    # Test-only GitHub project; never writes to the user registry/catalog.
    monkeypatch.setitem(REPOSITORIES, APP, 'test-owner/test-app')
WORKFLOW = '''name: Manual build
on: workflow_dispatch
permissions:
  contents: read
jobs:
  build:
    runs-on: [self-hosted, Windows, X64, paketleme-merkezi]
    steps: []
'''
RUNNER = {'id': 12, 'status': 'online', 'busy': False,
          'labels': [{'name': k} for k in ('self-hosted', 'Windows', 'X64', 'paketleme-merkezi')]}

class DispatchPreflightTests(unittest.TestCase):
    def call(self, **changes):
        args = dict(app=APP, commit_sha='a' * 40, workflow_text=WORKFLOW,
                    runner=RUNNER, repo_private=True, repo_admin=True)
        args.update(changes)
        return check_dispatch_readiness(**args)

    def test_pass_read_only(self):
        result = self.call()
        self.assertTrue(result['ready_for_manual_dispatch'])
        self.assertFalse(result['dispatched'])
    def test_reject_short_commit(self):
        with self.assertRaises(ValueError): self.call(commit_sha='main')
    def test_reject_wrong_app(self):
        with self.assertRaises(ValueError): self.call(app='unknown')
    def test_reject_public_repo(self):
        with self.assertRaises(ValueError): self.call(repo_private=False)
    def test_reject_no_admin(self):
        with self.assertRaises(ValueError): self.call(repo_admin=False)
    def test_reject_busy_runner(self):
        with self.assertRaises(ValueError): self.call(runner={**RUNNER, 'busy': True})
    def test_reject_wrong_labels(self):
        with self.assertRaises(ValueError): self.call(runner={**RUNNER, 'labels': []})
    def test_reject_unexpected_trigger(self):
        with self.assertRaises(ValueError): self.call(workflow_text=WORKFLOW.replace('workflow_dispatch', 'push'))

if __name__ == '__main__': unittest.main()
