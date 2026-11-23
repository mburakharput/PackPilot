import pytest
import unittest
from runner_candidate_review import review_candidate
from github_sync import REPOSITORIES

APP = 'gh-test-owner-test-app'


@pytest.fixture(autouse=True)
def example_repository(monkeypatch):
    # Test-only GitHub project; never writes to the user registry/catalog.
    monkeypatch.setitem(REPOSITORIES, APP, 'test-owner/test-app')
SHA = 'a' * 40

def package(app, commit=None):
    return {'app': app, 'repository': REPOSITORIES[app], 'commit': SHA,
            'run_id': 14, 'artifact_id': 25, 'artifact_name': 'candidate',
            'signed': False, 'published': False, 'release_eligible': False,
            'inspection': {'app': app, 'run_id': 14, 'artifact_id': 25,
                           'downloaded': True, 'temporary_sources_deleted': True,
                           'signed': False, 'release_eligible': False, 'independent_digest_verified': False}}

def evidence(app, run_id, commit):
    return {'app': app, 'repository': REPOSITORIES[app], 'run_id': run_id,
            'commit': commit, 'github_job_success_observed': True,
            'signing_allowed': False, 'release_eligible': False, 'trusted_attestation': False}

class CandidateReviewTests(unittest.TestCase):
    def test_review_fail_closed(self):
        result = review_candidate(APP, artifact_inspection=package, evidence_review=evidence)
        self.assertTrue(result['artifact_inspected'])
        self.assertFalse(result['signing_allowed'])
        self.assertFalse(result['release_eligible'])

    def test_bad_app(self):
        with self.assertRaises(ValueError):
            review_candidate('unknown', artifact_inspection=package, evidence_review=evidence)

    def test_mismatched_commit(self):
        with self.assertRaises(ValueError):
            review_candidate(APP, commit='b'*40, artifact_inspection=package, evidence_review=evidence)

    def test_unverified_download(self):
        def bad(app, commit=None):
            x=package(app, commit); x['inspection']['downloaded']=False; return x
        with self.assertRaises(ValueError):
            review_candidate(APP, artifact_inspection=bad, evidence_review=evidence)

    def test_mismatched_job(self):
        def bad(app, run_id, commit):
            x=evidence(app, run_id, commit);x['run_id']=run_id+1;return x
        with self.assertRaises(ValueError):
            review_candidate(APP, artifact_inspection=package, evidence_review=bad)

    def test_untrusted_result(self):
        def bad(app, run_id, commit):
            x=evidence(app, run_id, commit);x['github_job_success_observed']=False;return x
        with self.assertRaises(ValueError):
            review_candidate(APP, artifact_inspection=package, evidence_review=bad)


def test_artifact_id_mismatch_rejected():
    def bad(app, commit=None):
        result = package(app, commit)
        result['inspection']['artifact_id'] = 999
        return result
    with __import__('pytest').raises(ValueError):
        review_candidate(APP, artifact_inspection=bad, evidence_review=evidence)

def test_injected_release_permission_rejected():
    def bad(app, commit=None):
        result = package(app, commit)
        result['inspection']['release_eligible'] = True
        return result
    with __import__('pytest').raises(ValueError):
        review_candidate(APP, artifact_inspection=bad, evidence_review=evidence)

def test_fake_trusted_job_rejected():
    def bad(app, run_id, commit):
        result = evidence(app, run_id, commit)
        result['trusted_attestation'] = True
        return result
    with __import__('pytest').raises(ValueError):
        review_candidate(APP, artifact_inspection=package, evidence_review=bad)

def test_nonhex_commit_rejected():
    def bad(app, commit=None):
        result = package(app, commit)
        result['commit'] = 'z' * 40
        return result
    with __import__('pytest').raises(ValueError):
        review_candidate(APP, artifact_inspection=bad, evidence_review=evidence)
