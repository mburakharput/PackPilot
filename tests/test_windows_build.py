import json
from pathlib import Path
from types import SimpleNamespace
import pytest
import windows_build
from catalog import VERIFIED_BUILD
from paketleyici import main


def fixture_project(tmp_path):
    (tmp_path / 'packaging').mkdir()
    (tmp_path / 'packaging/build_windows.py').write_text('print("build")')
    (tmp_path / 'release-config.json').write_text(json.dumps({'version':'1.2.3'}))
    (tmp_path / 'tests').mkdir()
    return tmp_path


def test_historical_adapter_does_not_authorize_registered_releases():
    # Legacy test-build support is not a verified generic release permit.
    assert windows_build.SUPPORTED
    assert not windows_build.SUPPORTED.intersection(VERIFIED_BUILD)


def test_version_guard(monkeypatch, tmp_path):
    monkeypatch.setattr(windows_build.sys, 'platform', 'win32')
    project = fixture_project(tmp_path)
    with pytest.raises(ValueError, match='Sürüm uyuşmazlığı'):
        windows_build.plan(project, 'mizansen', '2.0.0')


def test_tests_run_before_build(monkeypatch, tmp_path):
    monkeypatch.setattr(windows_build.sys, 'platform', 'win32')
    project = fixture_project(tmp_path)
    calls=[]
    def runner(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0)
    windows_build.build_test(project, 'mediasist', runner=runner, emit=lambda _:None)
    assert len(calls)==2 and 'pytest' in calls[0] and '--maxfail=1' in calls[0] and 'build_windows.py' in calls[1][-1]


def test_failed_tests_prevent_build(monkeypatch, tmp_path):
    monkeypatch.setattr(windows_build.sys, 'platform', 'win32')
    project=fixture_project(tmp_path)
    calls=[]
    def runner(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=1)
    with pytest.raises(RuntimeError, match='Testler başarısız'):
        windows_build.build_test(project,'kanalizasyon',runner=runner)
    assert len(calls)==1


def test_missing_tests_blocks_build(monkeypatch, tmp_path):
    monkeypatch.setattr(windows_build.sys, 'platform', 'win32')
    project=fixture_project(tmp_path)
    (project/'tests').rmdir()
    with pytest.raises(ValueError, match='Test olmadan'):
        windows_build.plan(project,'playlist-studio')


def test_eokul_is_cli_choice(tmp_path):
    with pytest.raises(SystemExit) as exc:
        main(['--app','e-okul-yardimcisi','--source',str(tmp_path)])
    assert exc.value.code==1
