"""Prevent source-owned PowerShell from resurrecting a prerelease Inno output."""
from pathlib import Path
from source_windows_recipe import discover, retarget_release, inno_settings, installer_identity
from inno_package_customization import apply


def _fixture(tmp_path):
    source = tmp_path / 'original'
    folder = source / 'installer'
    folder.mkdir(parents=True)
    (folder / 'build-windows.ps1').write_text("$env:KAPCATCH_RELEASE_VERSION = '0.4.0-rc1'\n$env:KAPCATCH_SETUP_BASENAME = 'Kapcatch-Setup-0.4.0-RC1'\n", encoding='utf-8')
    (folder / 'Kapcatch-Windows.iss').write_text('#define MyAppVersion GetEnv("KAPCATCH_RELEASE_VERSION")\n#if MyAppVersion == ""\n#define MyAppVersion "0.4.0-rc1"\n#endif\n#define MySetupOutput GetEnv("KAPCATCH_SETUP_BASENAME")\n#if MySetupOutput == ""\n#define MySetupOutput "Kapcatch-Setup-0.4.0-RC1"\n#endif\n[Setup]\nAppName=Kapcatch\nAppPublisher=mburakharput\nAppVersion={#MyAppVersion}\nAppId={{7B3EA4F8-B6B6-45D5-AB29-9DE4F1E26518}\nOutputDir=..\\release\nOutputBaseFilename={#MySetupOutput}\n', encoding='utf-8')
    return source


def test_source_owned_script_cannot_overwrite_selected_installer_identity(tmp_path):
    source = _fixture(tmp_path)
    initial = discover(source, environment={})
    assert initial['artifact'] == 'release/Kapcatch-Setup-0.4.0-RC1.exe'
    plan, env = retarget_release(source, initial, '1.0.0', {})
    script_environment = {'KAPCATCH_RELEASE_VERSION': '0.4.0-rc1',
                          'KAPCATCH_SETUP_BASENAME': 'Kapcatch-Setup-0.4.0-RC1'}
    fresh = discover(source, environment=script_environment)
    assert fresh['version'] == '1.0.0'
    assert fresh['artifact'] == 'release/Kapcatch-Setup-1.0.0.exe'
    assert 'AppVersion=1.0.0' in (source/'installer'/'Kapcatch-Windows.iss').read_text()
    assert 'OutputBaseFilename=Kapcatch-Setup-1.0.0' in (source/'installer'/'Kapcatch-Windows.iss').read_text()
    assert env['KAPCATCH_RELEASE_VERSION'] == '1.0.0'


def test_custom_output_name_remains_pinned_with_old_script_environment(tmp_path):
    source = _fixture(tmp_path)
    plan, env = retarget_release(source, discover(source, environment={}), '1.0.0', {})
    plan, env = apply(source, plan, {'setup_name': 'Custom-{version}.exe'}, env)
    assert env['KAPCATCH_SETUP_BASENAME'] == 'Custom-1.0.0'
    old = {'KAPCATCH_RELEASE_VERSION': '0.4.0-rc1',
           'KAPCATCH_SETUP_BASENAME': 'Kapcatch-Setup-0.4.0-RC1'}
    assert discover(source, environment=old)['artifact'] == 'release/Custom-1.0.0.exe'
