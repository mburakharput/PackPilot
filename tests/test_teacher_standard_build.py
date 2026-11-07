from pathlib import Path
from types import SimpleNamespace
import pytest
from playlist_standard_build import run

ISS = '''[Setup]\nAppId={{10A435BD-555D-47AF-96A2-4557829C0131}\nAppName=Teacher\nDefaultDirName={localappdata}\\Programs\\OgretmenAsistani\n[Files]\nSource: "..\\dist\\OgretmenAsistani\\*"; DestDir: "{app}"; Flags: ignoreversion\n[Icons]\nName: "{autoprograms}\\Teacher"; Filename: "{sys}\\WindowsPowerShell\\v1.0\\powershell.exe"; Parameters: "-File launch.ps1"\nName: "{autodesktop}\\Teacher"; Filename: "{sys}\\WindowsPowerShell\\v1.0\\powershell.exe"; Tasks: desktopicon\n[Tasks]\nName: "desktopicon"; Description: "Masaustu"\n[Code]\nfunction InitializeSetup(): Boolean;\nbegin\n  Result := False;\nend;\n'''

def test_teacher_build_preserves_existing_installer(tmp_path):
    desktop = tmp_path / 'desktop'
    desktop.mkdir()
    (desktop/'setup.iss').write_text(ISS, encoding='utf8')
    (desktop/'build-windows.ps1').write_text('$env:PM_INNO_SETUP_SCRIPT',encoding='utf8')
    (tmp_path/'release-config.json').write_text('{}')
    checked=[]
    def runner(cmd, **kwargs):
        assert cmd[0] == 'powershell.exe'
        assert cmd[-1].endswith('build-windows.ps1')
        overlay=tmp_path/kwargs['env']['PM_INNO_SETUP_SCRIPT']
        data=overlay.read_text(encoding='utf8')
        assert 'InitializeSetup()' in data
        assert '{{10A435BD-555D-47AF-96A2-4557829C0131}' in data
        assert 'DefaultDirName={localappdata}' in data
        assert data.count('Name: "{autodesktop}') == 1
        checked.append(overlay)
        return SimpleNamespace(returncode=0)
    run(tmp_path,app='ogretmen-asistani',windows=True,runner=runner,emit=lambda msg:None)
    assert checked and not checked[0].exists()
    assert (desktop/'setup.iss').read_text(encoding='utf8') == ISS

def test_teacher_missing_builder_support_is_blocked(tmp_path):
    desktop=tmp_path/'desktop';desktop.mkdir()
    (desktop/'setup.iss').write_text(ISS)
    (desktop/'build-windows.ps1').write_text('echo nope')
    (tmp_path/'release-config.json').write_text('{}')
    with pytest.raises(RuntimeError,match='PM_INNO_SETUP_SCRIPT'):
        run(tmp_path,app='ogretmen-asistani',windows=True)
    assert len(list(desktop.glob('pm-standard-*'))) == 0
