from pathlib import Path
from types import SimpleNamespace
import pytest
from paranoya_build import run

ISS = r"""#define AppVersion "1.2.5.3"
[Setup]
AppId={{22874636-8296-42A7-8E61-56C5242C838F}
AppName=ParaNoya
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\ParaNoya
[Files]
Source: "..\dist\ParaNoya\*"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{group}\ParaNoya"; Filename: "{app}\ParaNoya.exe"
"""
REQUIRED = ('requirements-build.txt','ailefinans.py','ParaNoya.spec','verify_windows_icons.py')


def setup(tmp_path):
    (tmp_path/'installer').mkdir()
    (tmp_path/'installer'/'ParaNoya.iss').write_text(ISS)
    for item in REQUIRED:
        (tmp_path/item).write_text('x')
    compiler = tmp_path/'ISCC.exe'; compiler.write_text('mock')
    return compiler


def test_standard_overlay_is_passed_to_iscc_and_removed(tmp_path):
    compiler = setup(tmp_path)
    visited = []
    def runner(cmd, **kwargs):
        if 'Inno' not in str(cmd[0]) and str(cmd[0]) != str(compiler):
            pass
        if str(cmd[0]) == str(compiler):
            script = tmp_path/cmd[-1]
            assert script.is_file()
            text = script.read_text()
            assert 'Turkish.isl' in text and 'Tasks: desktopicon' in text
            assert 'AppId={{22874636-8296-42A7-8E61-56C5242C838F}' in text
            visited.append(script)
        if '--smoke-test' in cmd:
            Path(cmd[-1]).write_text('{}')
        return SimpleNamespace(returncode=0)
    run(tmp_path, '1.2.5.3', compiler=compiler, runner=runner, windows=True)
    assert len(visited)==1 and not visited[0].exists()
    assert (tmp_path/'installer'/'ParaNoya.iss').read_text() == ISS


def test_failing_compile_removes_overlay(tmp_path):
    compiler=setup(tmp_path)
    def runner(cmd, **kwargs):
        if '--smoke-test' in cmd:
            Path(cmd[-1]).write_text('{}')
        return SimpleNamespace(returncode=2 if str(cmd[0]) == str(compiler) else 0)
    with pytest.raises(RuntimeError,match='Inno Setup'):
        run(tmp_path,'1.2.5.3',compiler=compiler,runner=runner,windows=True)
    assert not list((tmp_path/'installer').glob('pm-standard-*.iss'))
