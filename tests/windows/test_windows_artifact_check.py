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


def test_legacy_workflow_cannot_produce_installer_for_unregistered_name(tmp_path):
    """Only the managed pipeline can build a registered application's installer."""
    from workflow import execute
    calls = []
    with pytest.raises(ValueError, match='Bilinmeyen uygulama'):
        execute('rundows', tmp_path, runner=lambda *a, **k: calls.append(a),
                output=tmp_path / 'preserved', emit=lambda _: None)
    assert calls == []
    assert not (tmp_path / 'output').exists()


def test_legacy_workflow_cannot_claim_success_without_installer(tmp_path):
    from workflow import execute
    calls = []
    with pytest.raises(ValueError, match='Bilinmeyen uygulama'):
        execute('rundows', tmp_path, runner=lambda *a, **k: calls.append(a),
                emit=lambda _: None)
    assert calls == []
    assert not list(tmp_path.rglob('*.exe'))
