from pathlib import Path
from types import SimpleNamespace
import pytest
from setup_standard_overlay import apply_standard, OverlayError
from playlist_standard_build import run

ISS = r'''[Setup]
AppId={{56a9ea1b-5e25-4c9b-acf3-b576dda217d8}
AppName=MediAsist
DefaultDirName={autopf}\MediAsist
SetupIconFile=..\tasarim\MediAsist.ico
[Files]
Source: "..\dist\MediAsist-Tasinabilir\*"; DestDir: "{app}"
[Icons]
Name: "{autoprograms}\MediAsist"; Filename: "{app}\MediAsist.exe"
[CustomMessages]
turkish.DesktopShortcut=Masaüstünde kısayol oluştur
english.DesktopShortcut=Create a desktop shortcut
[Code]
var DesktopShortcutCheck: TNewCheckBox;
procedure InitializeWizard;
begin
 DesktopShortcutCheck := TNewCheckBox.Create(WizardForm);
 DesktopShortcutCheck.Checked := False;
end;
procedure CurPageChanged(CurPageID: Integer);
begin end;
procedure CurStepChanged(CurStep: TSetupStep);
begin
 if DesktopShortcutCheck.Checked then
  CreateShellLink(ExpandConstant('{autodesktop}\MediAsist.lnk'), 'MediAsist', ExpandConstant('{app}\MediAsist.exe'), '', '', '', 0, SW_SHOWNORMAL);
end;
'''

def test_mediasist_preserves_custom_checkbox_without_second_shortcut(tmp_path):
    src=tmp_path/'setup.iss'; src.write_text(ISS,encoding='utf-8'); dst=tmp_path/'candidate.iss'
    result=apply_standard(src,dst)
    out=dst.read_text(encoding='utf-8')
    assert result['existing_custom_desktop_shortcut']
    assert out.count('TNewCheckBox.Create') == 1
    assert out.count('CreateShellLink(') == 1
    assert '[Tasks]' not in out
    assert 'Tasks: desktopicon' not in out
    assert out.count('Turkish.isl') == 1 and out.count('Default.isl') == 1
    assert src.read_text(encoding='utf-8') == ISS


def test_mediasist_rejects_modified_or_unknown_pascal(tmp_path):
    src=tmp_path/'setup.iss'; src.write_text(ISS.replace('DesktopShortcutCheck.Checked := False;', 'DesktopShortcutCheck.Checked := True;'), encoding='utf-8')
    with pytest.raises(OverlayError,match='sihirbaz'):
        apply_standard(src,tmp_path/'out.iss')
    assert not (tmp_path/'out.iss').exists()


def test_mediasist_adapter_uses_working_copy(tmp_path):
    root=tmp_path/'MediAsist'; (root/'packaging').mkdir(parents=True)
    (root/'packaging/setup.iss').write_text(ISS, encoding='utf-8')
    (root/'packaging/build_windows.py').write_text("import os\nos.environ.get('PM_INNO_SETUP_SCRIPT')")
    (root/'release-config.json').write_text('{"version":"test"}')
    used=[]
    def runner(argv,**kw):
        candidate=root/kw['env']['PM_INNO_SETUP_SCRIPT']
        assert candidate.exists()
        used.append(candidate)
        return SimpleNamespace(returncode=0)
    run(root,app='mediasist',runner=runner,windows=True)
    assert len(used)==1 and not used[0].exists()


def test_mediasist_failure_cleans_working_copy(tmp_path):
    root=tmp_path/'MediAsist'; (root/'packaging').mkdir(parents=True)
    (root/'packaging/setup.iss').write_text(ISS, encoding='utf-8')
    (root/'packaging/build_windows.py').write_text("import os\nos.environ.get('PM_INNO_SETUP_SCRIPT')")
    (root/'release-config.json').write_text('{}')
    used=[]
    def runner(argv,**kw):
        used.append(root/kw['env']['PM_INNO_SETUP_SCRIPT'])
        return SimpleNamespace(returncode=1)
    with pytest.raises(RuntimeError,match='başarısız'):
        run(root,app='mediasist',runner=runner,windows=True)
    assert len(used)==1 and not used[0].exists()
