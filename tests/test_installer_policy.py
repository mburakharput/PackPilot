from pathlib import Path
import pytest
from installer_policy import validate_inno_setup, InstallerPolicyError


def make(tmp_path, content):
    path = tmp_path / 'installer.iss'
    path.write_text(content, encoding='utf-8')
    return path


def test_good_native_program_files(tmp_path):
    p = make(tmp_path, '[Setup]\nDefaultDirName={autopf}\\RunDows\nArchitecturesInstallIn64BitMode=x64\n')
    assert validate_inno_setup(p, app_name='RunDows')['user_can_change_directory']


def test_macro_app_name(tmp_path):
    p = make(tmp_path, '[Setup]\nDefaultDirName={autopf}\\{#AppName}\nArchitecturesInstallIn64BitMode=x64compatible\n')
    assert validate_inno_setup(p, app_name='ParaNoya')['x64']

@pytest.mark.parametrize('dest', ['{localappdata}\\RunDows', 'C:\\Program Files\\RunDows',
                                  '{autopf}\\Another', '{autopf32}\\RunDows'])
def test_wrong_destination(tmp_path, dest):
    p = make(tmp_path, '[Setup]\nDefaultDirName='+dest+'\nArchitecturesInstallIn64BitMode=x64\n')
    with pytest.raises(InstallerPolicyError):
        validate_inno_setup(p, app_name='RunDows')


def test_missing_x64_mode(tmp_path):
    p = make(tmp_path, '[Setup]\nDefaultDirName={autopf}\\RunDows\n')
    with pytest.raises(InstallerPolicyError, match='64-bit'):
        validate_inno_setup(p, app_name='RunDows')


def test_cannot_disable_folder_choice(tmp_path):
    p = make(tmp_path, '[Setup]\nDefaultDirName={autopf}\\RunDows\nArchitecturesInstallIn64BitMode=x64\nDisableDirPage=yes\n')
    with pytest.raises(InstallerPolicyError):
        validate_inno_setup(p, app_name='RunDows')


def test_repeated_setting(tmp_path):
    p = make(tmp_path, '[Setup]\nDefaultDirName={autopf}\\RunDows\nDefaultDirName={autopf}\\RunDows\nArchitecturesInstallIn64BitMode=x64\n')
    with pytest.raises(InstallerPolicyError):
        validate_inno_setup(p)


def test_integration_guards_before_build():
    text = Path(__file__).resolve().parents[1].joinpath('src/packaging/paketleyici.py').read_text(encoding='utf-8')
    assert "validate_inno_setup(source / 'installer' / 'rundows.iss'" in text
    # No app-specific ParaNoya packaging command is needed in the generic engine.
    generic = Path(__file__).resolve().parents[1].joinpath('src/packaging/generic_windows_setup.py').read_text(encoding='utf-8')
    assert 'rewrite_generated_template' in generic
    assert 'safe_setup_basename' in generic
