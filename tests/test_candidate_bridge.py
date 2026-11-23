import hashlib
import pytest
from candidate_bridge import bind_candidate, CandidateBridgeError
from github_sync import REPOSITORIES

APP = 'gh-test-owner-test-app'


@pytest.fixture(autouse=True)
def example_repository(monkeypatch):
    # Test-only GitHub project; never writes to the user registry/catalog.
    monkeypatch.setitem(REPOSITORIES, APP, 'test-owner/test-app')
COMMIT = 'a'*40

def review():
    return {'app':APP,'repository':REPOSITORIES[APP], 'run_id':42, 'commit':COMMIT,
            'artifact_inspected':True,'github_job_success_observed':True,
            'independent_attestation_verified':False,'signing_allowed':False}

def package(tmp_path):
    path=tmp_path/'demo.zip';path.write_bytes(b'example candidate')
    return path,hashlib.sha256(path.read_bytes()).hexdigest()

def test_valid_candidate_stays_blocked(tmp_path):
    path,digest=package(tmp_path)
    result=bind_candidate(APP,path,review(),expected_artifact_sha256=digest)
    assert not result['candidate_validated']
    assert not result['signing_allowed']
    assert not result['release_eligible']

def test_digest_mismatch(tmp_path):
    path,_=package(tmp_path)
    with pytest.raises(CandidateBridgeError):bind_candidate(APP,path,review(),expected_artifact_sha256='0'*64)

def test_wrong_repo(tmp_path):
    path,digest=package(tmp_path);r=review();r['repository']='wrong/repo'
    with pytest.raises(CandidateBridgeError):bind_candidate(APP,path,r,expected_artifact_sha256=digest)

def test_unreviewed_run(tmp_path):
    path,digest=package(tmp_path);r=review();r['github_job_success_observed']=False
    with pytest.raises(CandidateBridgeError):bind_candidate(APP,path,r,expected_artifact_sha256=digest)

def test_reject_permission_escalation(tmp_path):
    path,digest=package(tmp_path);r=review();r['signing_allowed']=True
    with pytest.raises(CandidateBridgeError):bind_candidate(APP,path,r,expected_artifact_sha256=digest)

def test_reject_symlink(tmp_path):
    path,digest=package(tmp_path); link=tmp_path/'shortcut.zip';link.symlink_to(path)
    with pytest.raises(CandidateBridgeError):bind_candidate(APP,link,review(),expected_artifact_sha256=digest)
