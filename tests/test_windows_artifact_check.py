import json
import pytest
from windows_artifact_check import capture_before, validate_after
from artifact_guard import ArtifactError


def setup_rundows(tmp_path):
    (tmp_path/'release-config.json').write_text(json.dumps({'version':'1.2.3'}))
    (tmp_path/'output').mkdir()
    (tmp_path/'output/RunDows-1.2.3-Setup-x64.exe').write_bytes(b'old')
    return tmp_path/'output/RunDows-1.2.3-Setup-x64.exe'


def test_stale_installer_blocked(tmp_path):
    setup_rundows(tmp_path)
    v, before = capture_before(tmp_path,'rundows')
    with pytest.raises(ArtifactError,match='yeniden'):
        validate_after(tmp_path,'rundows',v,before)


def test_fresh_installer_accepted(tmp_path):
    p=setup_rundows(tmp_path)
    v,before=capture_before(tmp_path,'rundows','1.2.3')
    p.write_bytes(b'new build contents')
    result,sha=validate_after(tmp_path,'rundows',v,before)
    assert result==p and len(sha)==64


def test_version_changed_during_build_refused(tmp_path):
    setup_rundows(tmp_path)
    v,before=capture_before(tmp_path,'rundows')
    (tmp_path/'release-config.json').write_text(json.dumps({'version':'1.2.4'}))
    with pytest.raises(ArtifactError,match='sürüm değişti'):
        validate_after(tmp_path,'rundows',v,before)


def test_paranoya_version_from_installer(tmp_path):
    (tmp_path/'installer').mkdir()
    (tmp_path/'installer/ParaNoya.iss').write_text('#define AppVersion "2.3.4"\n')
    (tmp_path/'installer-output').mkdir()
    v,before=capture_before(tmp_path,'paranoya')
    assert v=='2.3.4' and before is None


def test_wrong_expected_version_refused(tmp_path):
    setup_rundows(tmp_path)
    with pytest.raises(ArtifactError,match='eşleşmiyor'):
        capture_before(tmp_path,'rundows','9.9.9')


def test_workflow_requires_fresh_installer(tmp_path):
    from workflow import execute
    from types import SimpleNamespace
    (tmp_path/'release-config.json').write_text(json.dumps({'version':'1.2.3'}))
    (tmp_path/'output').mkdir()
    calls=[]
    def runner(command, **kw):
        calls.append(command)
        if '--source' in command and command[1].endswith('playlist_standard_build.py'):
            binary = bytearray(256)
            binary[:2] = b'MZ'
            binary[60:64] = (128).to_bytes(4, 'little')
            binary[128:132] = b'PE\x00\x00'
            (tmp_path/'output/RunDows-1.2.3-Setup-x64.exe').write_bytes(binary)
        return SimpleNamespace(returncode=0, stdout='', stderr='')
    assert execute('rundows', tmp_path, runner=runner, emit=lambda _:None, output=tmp_path/'preserved',
                   source_verifier=lambda app, source: {'commit_sha': 'a' * 40})==0
    assert len(calls)==4


def test_workflow_refuses_missing_installer(tmp_path):
    from workflow import execute
    from types import SimpleNamespace
    (tmp_path/'release-config.json').write_text(json.dumps({'version':'1.2.3'}))
    (tmp_path/'output').mkdir()
    calls=[]
    def runner(command, **kw):
        calls.append(command)
        return SimpleNamespace(returncode=0,stdout='',stderr='')
    assert execute('rundows',tmp_path,runner=runner,emit=lambda _:None,
                   source_verifier=lambda app, source: {'commit_sha': 'a' * 40})==1
    assert len(calls)==4
