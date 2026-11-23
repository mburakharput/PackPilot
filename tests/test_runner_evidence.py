import pytest
import json
import unittest
from types import SimpleNamespace
from github_sync import REPOSITORIES
from runner_evidence import inspect_build_evidence

APP = 'gh-test-owner-test-app'
SHA = 'a' * 40
LABELS = ['self-hosted', 'Windows', 'X64', 'paketleme-merkezi']


def api(run=None, jobs=None, error=None):
    run = run if run is not None else dict(id=12, event='workflow_dispatch', status='completed',
                                          conclusion='success', head_sha=SHA)
    jobs = jobs if jobs is not None else [dict(id=4, run_id=12, status='completed',
                                             conclusion='success', labels=LABELS,
                                             steps=[dict(status='completed', conclusion='success')])]
    def invoke(args, **kwargs):
        if error:
            return SimpleNamespace(returncode=1, stdout='', stderr='SECRET')
        target = {'jobs': jobs} if '/jobs?' in args[-1] else run
        return SimpleNamespace(returncode=0, stdout=json.dumps(target), stderr='')
    return invoke


class EvidenceTests(unittest.TestCase):
    def check(self, **kwargs):
        return inspect_build_evidence(APP, 12, SHA, **kwargs)

    def test_success_is_not_trusted_attestation(self):
        result = self.check(call=api())
        self.assertTrue(result['observed_success'])
        for field in ('trusted_attestation', 'runner_isolation_proven', 'smoke_test_proven',
                      'signing_allowed', 'release_eligible', 'published'):
            self.assertFalse(result[field])

    def test_wrong_commit(self):
        with self.assertRaises(ValueError):
            self.check(call=api(run=dict(id=12, event='workflow_dispatch', status='completed',
                                         conclusion='success', head_sha='b'*40)))

    def test_wrong_runner(self):
        j=dict(id=4, run_id=12, status='completed', conclusion='success',
               labels=['self-hosted', 'Linux', 'X64', 'paketleme-merkezi'],
               steps=[dict(status='completed', conclusion='success')])
        with self.assertRaises(ValueError): self.check(call=api(jobs=[j]))

    def test_failed_step(self):
        j=dict(id=4, run_id=12, status='completed', conclusion='success', labels=LABELS,
               steps=[dict(status='completed', conclusion='failure')])
        with self.assertRaises(ValueError): self.check(call=api(jobs=[j]))

    def test_api_error_does_not_leak(self):
        with self.assertRaisesRegex(RuntimeError, 'erişilemiyor') as cm:
            self.check(call=api(error=True))
        self.assertNotIn('SECRET', str(cm.exception))

    def test_bad_identifier(self):
        with self.assertRaises(ValueError): inspect_build_evidence(APP, True, SHA, call=api())

    def test_empty_jobs(self):
        with self.assertRaises(ValueError): self.check(call=api(jobs=[]))


if __name__ == '__main__': unittest.main()


@pytest.fixture(autouse=True)
def example_repository(monkeypatch):
    monkeypatch.setitem(REPOSITORIES, APP, 'test-owner/test-app')
