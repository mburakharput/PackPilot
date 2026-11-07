import pytest
from common_setup_template import generate_setup, write_setup, SetupTemplateError
from installer_policy import validate_inno_setup


def test_standard_setup(tmp_path):
    content = generate_setup('Playlist Studio', '1.2.5', 'PlaylistStudio.exe', publisher='Publisher')
    file = tmp_path / 'new.iss'
    file.write_text(content, encoding='utf-8')
    assert validate_inno_setup(file, app_name='Playlist Studio')['x64']
    for item in ('AppVersion={#AppVersion}', 'SetupIconFile=app.ico', 'ShowLanguageDialog=yes',
                 'Languages\\Turkish.isl', 'compiler:Default.isl', 'Flags: unchecked',
                 'Tasks: desktopicon', 'DefaultDirName={autopf}\\{#AppName}'):
        assert item in content


def test_does_not_overwrite(tmp_path):
    path = tmp_path / 'installer.iss'
    write_setup(path, 'RunDows', '0.9.32', 'RunDows.exe')
    with pytest.raises(SetupTemplateError):
        write_setup(path, 'RunDows', '0.9.33', 'RunDows.exe')

@pytest.mark.parametrize('name,version,exe', [('Bad"Name', '1.0', 'x.exe'), ('RunDows','latest','x.exe'), ('RunDows','1.0','../x.exe')])
def test_invalid_input(name, version, exe):
    with pytest.raises(SetupTemplateError):
        generate_setup(name, version, exe)
