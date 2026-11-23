import hashlib
import json
from candidate_bridge_review import review_local_candidate, main
from github_sync import REPOSITORIES
import pytest

APP = 'gh-test-owner-test-app'


@pytest.fixture(autouse=True)
def example_repository(monkeypatch):
    # Test-only GitHub project; never writes to the user registry/catalog.
    monkeypatch.setitem(REPOSITORIES, APP, 'test-owner/test-app')
SHA = 'a' * 40


def reviewed(app):
    return {'app': app, 'repository': REPOSITORIES[app], 'commit': SHA,
            'run_id': 42, 'artifact_id': 43, 'artifact_name': 'package',
            'artifact_inspected': True, 'github_job_success_observed': True,
            'independent_attestation_verified': False, 'signing_allowed': False,
            'temporary_sources_deleted': True}


def package(tmp_path):
    path = tmp_path / 'sample.zip'
    path.write_bytes(b'test package')
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


def test_live_review_bound_but_never_authorized(tmp_path):
    path, sha = package(tmp_path)
    result = review_local_candidate(APP, path, sha, reviewer=reviewed)
    assert result['artifact_id'] == 43
    assert result['live_github_review_observed']
    assert not result['independent_digest_origin_verified']
    assert not result['signing_allowed']
    assert not result['release_eligible']


def test_bad_digest_blocks(tmp_path):
    path, _ = package(tmp_path)
    with pytest.raises(ValueError):
        review_local_candidate(APP, path, 'f' * 64, reviewer=reviewed)


def test_unsafe_review_blocks(tmp_path):
    path, sha = package(tmp_path)
    def unsafe(app):
        result = reviewed(app)
        result['signing_allowed'] = True
        return result
    with pytest.raises(ValueError):
        review_local_candidate(APP, path, sha, reviewer=unsafe)


def test_missing_cleanup_blocks(tmp_path):
    path, sha = package(tmp_path)
    def no_cleanup(app):
        result = reviewed(app)
        result['temporary_sources_deleted'] = False
        return result
    with pytest.raises(ValueError):
        review_local_candidate(APP, path, sha, reviewer=no_cleanup)


def test_bad_digest_format_blocks_before_network(tmp_path):
    path, _ = package(tmp_path)
    def must_not_call(app):
        raise AssertionError('network must not be called')
    with pytest.raises(ValueError):
        review_local_candidate(APP, path, 'bad', reviewer=must_not_call)


def test_cli_invalid_app_reports_error(tmp_path, capsys):
    path, sha = package(tmp_path)
    assert main(['--app', 'unknown', '--artifact', str(path), '--independent-sha256', sha]) == 2
    assert 'error' in json.loads(capsys.readouterr().out)
