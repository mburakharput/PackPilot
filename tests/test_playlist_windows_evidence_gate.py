import hashlib
import json
from playlist_windows_evidence_gate import review, TESTS


def fixture(tmp_path):
    name = 'PlaylistStudio-4.3.4-Setup-x64.exe'
    (tmp_path / name).write_bytes(b'not a real installer; fixture only')
    sha = hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()
    (tmp_path / (name + '.sha256')).write_text(f'{sha}  {name}\n')
    (tmp_path / 'build-provenance.json').write_text(json.dumps({
        'app': 'PlaylistStudio', 'version': '4.3.4', 'sha256': sha,
        'signed': False, 'commit': 'a' * 40,
    }))
    evidence = {'schema': 1, 'app': 'PlaylistStudio', 'version': '4.3.4',
                'installer_sha256': sha, 'source_commit': 'a' * 40,
                'authenticode_status': 'Valid',
                'tests': {name: {'status': 'pass', 'notes': 'manual observation'} for name in TESTS}}
    path = tmp_path / 'windows-evidence.json'
    path.write_text(json.dumps(evidence))
    return evidence, path


def test_matching_manual_evidence_does_not_authorize_release(tmp_path):
    _, path = fixture(tmp_path)
    result = review(tmp_path, path)
    assert result['manual_evidence_consistent']
    assert not result['windows_e2e_verified'] and not result['release_authorized']


def test_modified_installer_fails(tmp_path):
    _, path = fixture(tmp_path)
    (tmp_path / 'PlaylistStudio-4.3.4-Setup-x64.exe').write_bytes(b'changed')
    assert not review(tmp_path, path)['manual_evidence_consistent']


def test_wrong_commit_fails(tmp_path):
    evidence, path = fixture(tmp_path)
    evidence['source_commit'] = 'b' * 40
    path.write_text(json.dumps(evidence))
    assert not review(tmp_path, path)['manual_evidence_consistent']


def test_missing_upgrade_evidence_fails(tmp_path):
    evidence, path = fixture(tmp_path)
    del evidence['tests']['upgrade']
    path.write_text(json.dumps(evidence))
    assert not review(tmp_path, path)['manual_evidence_consistent']


def test_missing_authenticode_fails(tmp_path):
    evidence, path = fixture(tmp_path)
    evidence['authenticode_status'] = 'NotSigned'
    path.write_text(json.dumps(evidence))
    assert not review(tmp_path, path)['manual_evidence_consistent']
