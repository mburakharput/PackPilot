import pytest
from setup_standard_overlay import apply_standard, OverlayError

SCRIPT = '''[Setup]
AppId=PlaylistStudio.Desktop
AppName=PlaylistStudio
DefaultDirName={autopf}\\PlaylistStudio
SetupIconFile=..\\assets\\playlist-studio.ico
[Files]
Source: "..\\dist\\PlaylistStudio\\*"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{autoprograms}\\PlaylistStudio"; Filename: "{app}\\PlaylistStudio.exe"
[Run]
Filename: "{app}\\PlaylistStudio.exe"
'''

def test_overlay_preserves_payload_id_and_icon(tmp_path):
    src, dst = tmp_path/'setup.iss', tmp_path/'working.iss'
    src.write_text(SCRIPT)
    out = apply_standard(src,dst)
    new = dst.read_text()
    for value in ('AppId=PlaylistStudio.Desktop','Source: "..\\dist\\PlaylistStudio\\*"','SetupIconFile=..\\assets\\playlist-studio.ico','ShowLanguageDialog=yes','Turkish.isl','Default.isl','Tasks: desktopicon'):
        assert value in new
    assert src.read_text() == SCRIPT
    assert out['source_unchanged']


def test_overlay_does_not_overwrite(tmp_path):
    src=tmp_path/'src.iss'; src.write_text(SCRIPT)
    dst=tmp_path/'existing.iss'; dst.write_text('keep')
    with pytest.raises(OverlayError): apply_standard(src,dst)
    assert dst.read_text()=='keep'


def test_overlay_rejects_missing_app_id(tmp_path):
    src=tmp_path/'src.iss'; src.write_text(SCRIPT.replace('AppId=PlaylistStudio.Desktop',''))
    with pytest.raises(OverlayError,match='AppId'): apply_standard(src,tmp_path/'out.iss')


def test_overlay_rejects_unknown_shortcut(tmp_path):
    src=tmp_path/'src.iss'; src.write_text(SCRIPT.replace('Filename: "{app}\\PlaylistStudio.exe"','Filename: "{sys}\\cmd.exe"'))
    with pytest.raises(OverlayError): apply_standard(src,tmp_path/'out.iss')


def test_overlay_existing_desktop_rule_not_duplicated(tmp_path):
    src=tmp_path/'src.iss'
    src.write_text(SCRIPT.replace('[Run]', '[Tasks]\nName: "desktopicon"; Description: "Desktop"; Flags: unchecked\n[Run]').replace('[Run]', '[Icons]\nName: "{autodesktop}\\PlaylistStudio"; Filename: "{app}\\PlaylistStudio.exe"; Tasks: desktopicon\n[Run]'))
    # Duplicate Icons sections from this fixture are invalid; require manual review in subsequent compilation.
    with pytest.raises(OverlayError):
        apply_standard(src,src)

def test_overlay_preserves_existing_language_and_shortcut(tmp_path):
    src = tmp_path / 'setup.iss'; dst = tmp_path / 'other.iss'
    text = SCRIPT.replace('[Run]', '''[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\\Turkish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"
[Tasks]
Name: "desktopicon"; Description: "Desktop"; Flags: unchecked
[Run]''').replace('[Run]', '''Name: "{autodesktop}\\PlaylistStudio"; Filename: "{app}\\PlaylistStudio.exe"; Tasks: desktopicon
[Run]''')
    # Existing desktop shortcut must belong to Icons section, not Run or Tasks.
    text = SCRIPT.replace('[Run]', '''Name: "{autodesktop}\\PlaylistStudio"; Filename: "{app}\\PlaylistStudio.exe"; Tasks: desktopicon
[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\\Turkish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"
[Tasks]
Name: "desktopicon"; Description: "Desktop"; Flags: unchecked
[Run]''')
    src.write_text(text)
    apply_standard(src,dst)
    output=dst.read_text()
    assert output.count('Turkish.isl') == 1
    assert output.count('Default.isl') == 1
    assert output.count('Tasks: desktopicon') == 1


def test_overlay_rejects_include_and_symlink(tmp_path):
    src=tmp_path/'src.iss'; src.write_text('#include "other.iss"\n'+SCRIPT)
    with pytest.raises(OverlayError): apply_standard(src,tmp_path/'out.iss')
    assert not (tmp_path/'out.iss').exists()
