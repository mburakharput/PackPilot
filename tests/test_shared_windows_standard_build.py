from pathlib import Path
from types import SimpleNamespace
import pytest
from playlist_standard_build import run
from setup_standard_overlay import apply_standard, OverlayError

ISS = """[Setup]
AppId={app}.Desktop
AppName={app}
[Files]
Source: "..\\dist\\{app}\\*"; DestDir: "{{app}}"
[Icons]
Name: "{{autoprograms}}\\{app}"; Filename: "{{app}}\\{app}.exe"
"""

@pytest.mark.parametrize('app,label', [('kanalizasyon','Kanal-i-zasyon'),('mizansen','Mizansen')])
def test_common_build_uses_overlay_and_cleans(tmp_path, app, label):
    root=tmp_path/app; (root/'packaging').mkdir(parents=True)
    (root/'packaging/setup.iss').write_text(ISS.format(app=label))
    (root/'packaging/build_windows.py').write_text("import os\nx=os.environ.get('PM_INNO_SETUP_SCRIPT')")
    (root/'release-config.json').write_text('{"version":"1"}')
    seen=[]
    def runner(cmd,**kwargs):
        candidate=root/kwargs['env']['PM_INNO_SETUP_SCRIPT']
        data=candidate.read_text()
        assert 'Turkish.isl' in data and 'english.DesktopShortcut=' in data
        assert 'AppId='+label+'.Desktop' in data
        seen.append(candidate)
        return SimpleNamespace(returncode=0)
    run(root,app=app,runner=runner,windows=True)
    assert len(seen)==1 and not seen[0].exists()


def test_custom_wizard_code_is_blocked(tmp_path):
    src=tmp_path/'setup.iss'; src.write_text(ISS.format(app='MediAsist')+'\n[Code]\nprocedure InitializeWizard; begin end;\n')
    with pytest.raises(OverlayError, match='sihirbaz'):
        apply_standard(src,tmp_path/'out.iss')


def test_unknown_app_blocked(tmp_path):
    with pytest.raises(ValueError,match='incelenmiş'):
        run(tmp_path,app='anything',windows=True)


def test_rundows_powershell_overlay_and_install_scope_retained(tmp_path):
    root=tmp_path/'RunDows'; (root/'installer').mkdir(parents=True)
    (root/'installer/rundows.iss').write_text(
        '[Setup]\nAppId={{E1480BF4-3A9A-459A-A76B-9CA100A91FA2}\n'
        'DefaultDirName={localappdata}\\Programs\\RunDows\nPrivilegesRequired=lowest\n'
        '[Languages]\nName: "turkish"; MessagesFile: "compiler:Languages\\Turkish.isl"\n'
        '[Files]\nSource: "..\\dist\\RunDows\\*"; DestDir: "{app}"\n'
        '[Icons]\nName: "{group}\\RunDows"; Filename: "{app}\\RunDows.exe"\n'
        'Name: "{autodesktop}\\RunDows"; Filename: "{app}\\RunDows.exe"; Tasks: desktopicon\n'
        '[Tasks]\nName: "desktopicon"; Description: "Masaüstü kısayolu oluştur"; GroupDescription: "Kısayollar:"\n', encoding='utf-8')
    (root/'Windows_Kurulum_Olustur.ps1').write_text('$setupScript = $env:PM_INNO_SETUP_SCRIPT')
    (root/'release-config.json').write_text('{"version":"0.9.32"}')
    seen=[]
    def runner(cmd, **kwargs):
        assert cmd[:5] == ['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File']
        candidate=root/kwargs['env']['PM_INNO_SETUP_SCRIPT']
        iss=candidate.read_text(encoding='utf-8')
        assert 'AppId={{E1480BF4-3A9A-459A-A76B-9CA100A91FA2}' in iss
        assert 'DefaultDirName={localappdata}\\Programs\\RunDows' in iss
        assert 'PrivilegesRequired=lowest' in iss
        assert 'English' not in iss or 'english' in iss
        assert 'Default.isl' in iss and 'Flags: unchecked' in iss
        seen.append(candidate)
        return SimpleNamespace(returncode=0)
    run(root,app='rundows',runner=runner,windows=True)
    assert len(seen)==1 and not seen[0].exists()

def test_rundows_script_without_overlay_support_uses_existing_recipe(tmp_path):
    root=tmp_path; (root/'installer').mkdir()
    installer=root/'installer/rundows.iss'
    installer.write_text(ISS.format(app='RunDows'))
    (root/'Windows_Kurulum_Olustur.ps1').write_text('Write-Host old')
    (root/'release-config.json').write_text('{"version":"1"}')
    before=installer.read_bytes()
    calls=[]
    result=run(root,app='rundows',windows=True,
               runner=lambda command,**kwargs: (calls.append((command,kwargs)) or
                                                  SimpleNamespace(returncode=0)))
    assert result['overlay_used'] is False
    assert result['candidate_only'] and result['published'] is False
    assert calls[0][0][-2:] == ['-File', str((root/'Windows_Kurulum_Olustur.ps1').resolve())]
    assert 'env' not in calls[0][1]
    assert installer.read_bytes()==before
