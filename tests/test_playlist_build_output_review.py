import hashlib
import json
from playlist_build_output_review import inspect


def build_fixture(tmp_path, version='4.3.4', commit='a'*40):
    name = f'PlaylistStudio-{version}-Setup-x64.exe'
    content = b'MZ-test-file-only'
    (tmp_path/name).write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    (tmp_path/(name+'.sha256')).write_text(f'{digest}  {name}\n', encoding='ascii')
    (tmp_path/'build-provenance.json').write_text(json.dumps({'app':'PlaylistStudio','version':version,'sha256':digest,'commit':commit,'signed':False}),encoding='utf-8')
    return name


def test_consistent_files_do_not_claim_installed_or_signed(tmp_path):
    build_fixture(tmp_path)
    r=inspect(tmp_path)
    assert r['local_output_consistent']
    assert not r['release_approved'] and not r['authenticode_verified'] and not r['windows_installed_tested']


def test_missing_installer_is_blocked(tmp_path):
    assert inspect(tmp_path)['issues']


def test_corrupt_sha_is_blocked(tmp_path):
    name=build_fixture(tmp_path)
    (tmp_path/(name+'.sha256')).write_text('0'*64+'  '+name)
    assert any('SHA-256' in issue for issue in inspect(tmp_path)['issues'])


def test_unverified_commit_is_blocked(tmp_path):
    build_fixture(tmp_path,commit='local-unverified')
    assert any('commit' in issue for issue in inspect(tmp_path)['issues'])


def test_wrong_provenance_version_is_blocked(tmp_path):
    build_fixture(tmp_path)
    p=tmp_path/'build-provenance.json'; data=json.loads(p.read_text());data['version']='4.3.3';p.write_text(json.dumps(data))
    assert any('eşleşmiyor' in issue for issue in inspect(tmp_path)['issues'])
