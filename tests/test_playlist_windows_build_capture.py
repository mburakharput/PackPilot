import hashlib
import json
import pytest
from playlist_windows_build_capture import capture


def built(tmp_path):
    version = '4.3.4'
    name = f'PlaylistStudio-{version}-Setup-x64.exe'
    content = b'fixture only - not windows exe'
    digest = hashlib.sha256(content).hexdigest()
    (tmp_path / name).write_bytes(content)
    (tmp_path / (name + '.sha256')).write_text(f'{digest}  {name}\n', encoding='ascii')
    (tmp_path / 'build-provenance.json').write_text(json.dumps({
        'app': 'PlaylistStudio', 'version': version, 'sha256': digest,
        'commit': 'a'*40, 'signed': False
    }))
    return digest


def test_capture_only_records_observed_build_facts(tmp_path):
    digest = built(tmp_path)
    dest = tmp_path / 'evidence.json'
    output = capture(tmp_path, dest, authenticode_status='NotSigned')
    assert output['installer_sha256'] == digest
    assert output['source_commit'] == 'a'*40
    assert output['authenticode_status'] == 'NotSigned'
    assert all(x['status'] == 'not_run' for x in output['tests'].values())
    assert output['independent_windows_review_required']
    saved = json.loads(dest.read_text(encoding='utf-8'))
    assert saved['installer_sha256'] == output['installer_sha256']
    assert saved['source_commit'] == output['source_commit']
    assert saved['authenticode_status'] == output['authenticode_status']
    assert saved['tests'] == output['tests']


def test_capture_does_not_overwrite_evidence(tmp_path):
    built(tmp_path)
    dest = tmp_path / 'evidence.json'
    dest.write_text('existing')
    with pytest.raises(FileExistsError):
        capture(tmp_path, dest)
    assert dest.read_text() == 'existing'


def test_capture_rejects_tampered_installer(tmp_path):
    built(tmp_path)
    (tmp_path / 'PlaylistStudio-4.3.4-Setup-x64.exe').write_bytes(b'changed')
    with pytest.raises(ValueError, match='doğrulanamadı'):
        capture(tmp_path, tmp_path / 'evidence.json')


def test_capture_rejects_unrecognized_signature_state(tmp_path):
    built(tmp_path)
    with pytest.raises(ValueError, match='Authenticode'):
        capture(tmp_path, tmp_path / 'evidence.json', authenticode_status='FakeValid')
