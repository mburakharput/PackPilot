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
    tasks = dict((line.split('"')[1], line) for line in content.splitlines() if line.startswith('Name: "')
                 and 'GroupDescription:' in line)
    assert '{cm:CreateStartMenuShortcut}' in tasks['startmenuicon']
    assert 'unchecked' not in tasks['startmenuicon']
    assert 'unchecked' in tasks['desktopicon']
    assert 'tr.CreateStartMenuShortcut=Başlat menüsü kısayolu oluşturulsun' in content
    assert 'en.CreateStartMenuShortcut=Create a Start menu shortcut' in content


def test_does_not_overwrite(tmp_path):
    path = tmp_path / 'installer.iss'
    write_setup(path, 'RunDows', '0.9.32', 'RunDows.exe')
    with pytest.raises(SetupTemplateError):
        write_setup(path, 'RunDows', '0.9.33', 'RunDows.exe')


@pytest.mark.parametrize('language,excluded', [('tr', 'en'), ('en', 'tr')])
def test_single_language_retains_only_its_shortcut_translation(language, excluded):
    from inno_package_customization import rewrite_generated_template

    template = generate_setup('Example', '1.2.3', 'Example.exe')
    content, _ = rewrite_generated_template(template, {'setup_language': language})
    assert f'{language}.CreateStartMenuShortcut=' in content
    assert f'{excluded}.CreateStartMenuShortcut=' not in content

@pytest.mark.parametrize('name,version,exe', [('Bad"Name', '1.0', 'x.exe'), ('RunDows','latest','x.exe'), ('RunDows','1.0','../x.exe')])
def test_invalid_input(name, version, exe):
    with pytest.raises(SetupTemplateError):
        generate_setup(name, version, exe)
