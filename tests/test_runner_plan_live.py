import pytest
import json
import unittest
from types import SimpleNamespace
from github_sync import REPOSITORIES
from runner_plan_live import build_live_plan
APP, REPO = 'gh-test-owner-test-app', 'test-owner/test-app'
SHA = 'a' * 40

def mock_preflight(app, sha):
    return {'live_github_checked': True, 'ready_for_manual_dispatch': True,
            'repository': REPO, 'commit_sha': sha, 'workflow_file': 'paketleme-merkezi.yml', 'runner_id': 12}

class LivePlanTests(unittest.TestCase):
    def test_valid_plan_read_only(self):
        commands = []
        def call(cmd, **kw):
            commands.append(cmd)
            return SimpleNamespace(returncode=0, stdout=json.dumps({'commit': {'sha': SHA}}))
        result = build_live_plan(APP, call=call, preflight=mock_preflight)
        self.assertFalse(result['dispatched'])
        self.assertEqual(result['reviewed_commit'], SHA)
        self.assertEqual(commands[0][2], '--method')
        self.assertEqual(commands[0][3], 'GET')
    def test_invalid_branch(self):
        for branch in ('../bad', 'refs/heads/main', 'bad name'):
            with self.subTest(branch=branch), self.assertRaises(ValueError):
                build_live_plan(APP, branch)
    def test_missing_permission(self):
        def call(*a, **kw): return SimpleNamespace(returncode=1, stdout='secret')
        with self.assertRaisesRegex(RuntimeError, 'erişilemiyor'):
            build_live_plan(APP, call=call)
    def test_malformed_response(self):
        def call(*a, **kw): return SimpleNamespace(returncode=0, stdout='{}')
        with self.assertRaises(RuntimeError): build_live_plan(APP, call=call)
    def test_preflight_denied(self):
        def call(*a, **kw): return SimpleNamespace(returncode=0, stdout=json.dumps({'commit': {'sha': SHA}}))
        with self.assertRaises(ValueError):
            build_live_plan(APP, call=call, preflight=lambda *a: {'live_github_checked': False})


@pytest.fixture(autouse=True)
def example_repository(monkeypatch):
    monkeypatch.setitem(REPOSITORIES, APP, 'test-owner/test-app')
