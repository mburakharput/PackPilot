import pytest
import unittest
from runner_job_plan import prepare_build_request
from github_sync import REPOSITORIES

APP, REPO = 'gh-test-owner-test-app', 'test-owner/test-app'
SHA = 'a' * 40
PREFLIGHT = {'live_github_checked': True, 'ready_for_manual_dispatch': True,
             'repository': REPO, 'commit_sha': SHA,
             'workflow_file': 'paketleme-merkezi.yml', 'runner_id': 51}

class RunnerJobPlanTests(unittest.TestCase):
    def plan(self, **kwargs):
        params = {'branch': 'main', 'branch_head': SHA}
        params.update(kwargs)
        return prepare_build_request(PREFLIGHT, **params)

    def test_plan_does_not_dispatch_or_publish(self):
        plan = self.plan()
        self.assertFalse(plan['dispatched'])
        self.assertFalse(plan['published'])
        self.assertEqual(plan['inputs']['expected_commit'], SHA)
        self.assertEqual(plan['inputs']['publish'], 'false')

    def test_changed_branch_head_rejected(self):
        with self.assertRaises(ValueError): self.plan(branch_head='b' * 40)

    def test_untrusted_preflight_rejected(self):
        with self.assertRaises(ValueError): prepare_build_request({**PREFLIGHT, 'live_github_checked': False}, branch='main', branch_head=SHA)

    def test_unsafe_branch_rejected(self):
        for branch in ('../../escape', 'refs/heads/main', '-bad', 'bad name', 'hello@{x'):
            with self.subTest(branch=branch), self.assertRaises(ValueError): self.plan(branch=branch)

    def test_different_workflow_rejected(self):
        with self.assertRaises(ValueError): self.plan(workflow='windows-release.yml')

    def test_unknown_repo_rejected(self):
        with self.assertRaises(ValueError): prepare_build_request({**PREFLIGHT, 'repository': 'evil/unknown'}, branch='main', branch_head=SHA)

if __name__ == '__main__': unittest.main()


@pytest.fixture(autouse=True)
def example_repository(monkeypatch):
    monkeypatch.setitem(REPOSITORIES, APP, 'test-owner/test-app')
