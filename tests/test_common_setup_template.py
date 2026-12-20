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
def test_packpilot_wizard_uses_branded_bitmap(tmp_path):
    from pathlib import Path
    from PySide6.QtGui import QImage
    from windows_icon import write_wizard_bitmap
    from common_setup_template import generate_setup

    path = tmp_path / 'wizard-logo.bmp'
    write_wizard_bitmap(Path(__file__).resolve().parents[1] / 'assets' / 'packpilot-logo.png', path)
    image = QImage(str(path))
    assert (image.width(), image.height()) == (328, 628)
    assert any(image.pixelColor(x, y) != image.pixelColor(0, 0)
               for x in range(44, 284, 20) for y in range(194, 434, 20))
    assert 'WizardImageFile=wizard-logo.bmp' in generate_setup('PackPilot', '1.3.28', 'PackPilot.exe', wizard_logo=True)
    assert 'WizardImageFile' not in generate_setup('Example', '1.0.0', 'Example.exe')


