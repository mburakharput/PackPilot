from pathlib import Path
from types import SimpleNamespace
import pytest
from playlist_standard_build import run

ISS = '''#define AppVersion "4.3.4"
[Setup]
AppId=PlaylistStudio.Desktop
AppName=PlaylistStudio
AppVersion={#AppVersion}
[Files]
Source: "..\\dist\\PlaylistStudio\\*"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{autoprograms}\\PlaylistStudio"; Filename: "{app}\\PlaylistStudio.exe"
'''


def make_checkout(p):
    (p/'packaging').mkdir()
    (p/'packaging'/'setup.iss').write_text(ISS, encoding='utf-8')
    (p/'packaging'/'build_windows.py').write_text("import os\nx=os.environ.get('PM_INNO_SETUP_SCRIPT', 'packaging/setup.iss')\n")
    (p/'release-config.json').write_text('{"version":"4.3.4"}')


def test_uses_temporary_setup_and_removes_it(tmp_path):
    make_checkout(tmp_path)
    checked = []
    def runner(cmd, **kwargs):
        assert kwargs['cwd'] == str(tmp_path)
        candidate = tmp_path/kwargs['env']['PM_INNO_SETUP_SCRIPT']
        assert candidate.is_file()
        data = candidate.read_text()
        assert 'Turkish.isl' in data and 'desktopicon' in data
        assert 'AppId=PlaylistStudio.Desktop' in data
        checked.append(candidate)
        return SimpleNamespace(returncode=0)
    run(tmp_path,runner=runner,windows=True)
    assert len(checked)==1 and not checked[0].exists()
    assert (tmp_path/'packaging'/'setup.iss').read_text() == ISS


def test_failure_removes_overlay(tmp_path):
    make_checkout(tmp_path)
    def runner(cmd, **kwargs):return SimpleNamespace(returncode=4)
    with pytest.raises(RuntimeError,match='başarısız'):
        run(tmp_path,runner=runner,windows=True)
    assert not list((tmp_path/'packaging').glob('pm-standard-*.iss'))


def test_unreviewed_builder_is_refused(tmp_path):
    make_checkout(tmp_path)
    (tmp_path/'packaging'/'build_windows.py').write_text('print("no opt-in")')
    with pytest.raises(RuntimeError,match='PM_INNO_SETUP_SCRIPT'):
        run(tmp_path,windows=True)
    assert not list((tmp_path/'packaging').glob('pm-standard-*.iss'))


def test_linux_refused(tmp_path):
    make_checkout(tmp_path)
    with pytest.raises(RuntimeError,match='Windows'):
        run(tmp_path,windows=False)
