from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
import json
import subprocess
import sys
from pathlib import Path

import pytest

from inno_package_customization import apply
from package_customization_rules import parse_preferences
from source_windows_recipe import discover, retarget_release


def sample(tmp_path):
    source=tmp_path/'copied-source'; (source/'installer').mkdir(parents=True)
    (source/'installer'/'build-windows.ps1').write_text('Write-Output build\n',encoding='utf-8')
    (source/'installer'/'App.iss').write_text('''#define AppVersion GetEnv("RELEASE_VERSION")
#if AppVersion == ""
#define AppVersion "1.2.4"
#endif
#define SetupName GetEnv("SETUP_NAME")
#if SetupName == ""
#define SetupName "App-1.2.4"
#endif
#define AppName "Example"
[Setup]
AppName={#AppName}
AppPublisher=Publisher
AppVersion={#AppVersion}
AppId={{7B3EA4F8-B6B6-45D5-AB29-9DE4F1E26518}
OutputDir=..\\release
OutputBaseFilename={#SetupName}
DefaultDirName={autopf}\\Example
Compression=lzma2
SetupIconFile=default.ico

[Tasks]
Name: "startmenuicon"; Description: "Start menu shortcut"
Name: "desktopicon"; Description: "Desktop shortcut"; Flags: unchecked

[Files]
Source: "foo"; DestDir: "{app}"

[Icons]
Name: "{group}\\Example"; Filename: "{app}\\App.exe"; Tasks: startmenuicon
Name: "{autodesktop}\\Example"; Filename: "{app}\\App.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\\App.exe"; Flags: nowait postinstall skipifsilent
''',encoding='utf-8')
    return source


def test_target_version_and_output_are_authoritative(tmp_path):
    source=sample(tmp_path)
    original=(source/'installer'/'App.iss').read_bytes()
    initial=discover(source,environment={})
    assert initial['version']=='1.2.4'
    retargeted, env=retarget_release(source,initial,'3.6',{})
    changed, env=apply(source,retargeted,{'setup_name':'Acme-{version}.exe','installation':'appdata','desktop_shortcut':'yes','start_shortcut':'no','launch_after_install':'no','compression':'zip'},env)
    assert changed['version']=='3.6'
    assert changed['artifact']=='release/Acme-3.6.exe'
    assert env['SETUP_NAME']=='Acme-3.6'
    text=(source/'installer'/'App.iss').read_text()
    assert 'DefaultDirName={localappdata}\\{#AppName}' in text
    assert 'Compression=zip' in text
    assert 'Tasks: startmenuicon' not in text
    assert 'Tasks: desktopicon' in text
    assert 'postinstall' not in text
    assert original != (source/'installer'/'App.iss').read_bytes()


def test_invalid_preference_fails_closed(tmp_path):
    source=sample(tmp_path)
    plan=discover(source,environment={})
    with pytest.raises(ValueError,match='desteklemiyor'):
        apply(source,plan,{'uninstall_data':'remove'}, {})
    with pytest.raises(ValueError,match='güvenli değil'):
        apply(source,plan,{'setup_name':'../unsafe.exe'}, {})
    with pytest.raises(ValueError,match='tanımlanmamış'):
        apply_missing_task(source,plan)


def apply_missing_task(source,plan):
    path=source/'installer'/'App.iss'
    path.write_text(path.read_text().replace('Name: "desktopicon";', 'Name: "other";'))
    refreshed=discover(source,environment={})
    return apply(source,refreshed,{'desktop_shortcut':'no'}, {})


def test_cli_accepts_customization_arg_and_rejects_unknown_fields(tmp_path):
    root=Path(__file__).resolve().parents[2]
    cmd=[sys.executable, str(root/'src/packaging/generic_exe.py'),'--help']
    result=subprocess.run(cmd,capture_output=True,text=True,check=True)
    assert '--customization-json' in result.stdout
    assert parse_preferences(json.dumps({'installation':'appdata'}))=={'installation':'appdata'}
    for obj in [{'unknown':1},{'installation':'DELETE'},['not-object'],{'icon':'abc\nxyz'}]:
        with pytest.raises(ValueError):parse_preferences(json.dumps(obj))


def test_original_source_is_not_edited(tmp_path):
    from shutil import copytree
    source=sample(tmp_path)
    original=(source/'installer'/'App.iss').read_bytes()
    workspace=tmp_path/'workspace'
    copytree(source,workspace)
    plan=discover(workspace,environment={})
    plan,env=retarget_release(workspace,plan,'3.6',{})
    apply(workspace,plan,{'compression':'zip'},env)
    assert (source/'installer'/'App.iss').read_bytes()==original


def test_generated_inno_template_uses_selected_install_and_shortcuts():
    from common_setup_template import generate_setup
    from inno_package_customization import rewrite_generated_template, safe_setup_basename
    source=generate_setup('Sample','3.6','Sample.exe',publisher='Publisher')
    output,changed=rewrite_generated_template(source,{
        'installation':'appdata','desktop_shortcut':'yes',
        'start_shortcut':'no','launch_after_install':'no','compression':'zip'})
    assert 'DefaultDirName={localappdata}\\{#AppName}' in output
    assert 'Tasks: startmenuicon' not in output
    assert 'Tasks: desktopicon' in output
    assert 'Flags: unchecked' not in output
    assert 'postinstall' not in output
    assert 'Compression=zip' in output
    assert len(changed)==5
    assert safe_setup_basename('Sample-{version}.exe','Sample','3.6')=='Sample-3.6'
    assert safe_setup_basename('', 'Sample', '3.6') is None
    with pytest.raises(ValueError): safe_setup_basename('../App.exe','Sample','3.6')


def test_language_selection_rewrites_generated_inno_without_silent_fallback():
    from common_setup_template import generate_setup
    from inno_package_customization import rewrite_generated_template
    out,changed=rewrite_generated_template(generate_setup('Sample','3.6','Sample.exe'), {'setup_language':'tr','desktop_shortcut':'yes'})
    assert 'Name: "tr"; MessagesFile:' in out
    assert 'Name: "en"; MessagesFile:' not in out
    assert 'ShowLanguageDialog=no' in out
    assert 'UsePreviousLanguage=no' in out
    assert 'UsePreviousTasks=no' in out
    assert changed['setup_language']=='tr'


def test_setup_filename_uses_payload_bitness():
    from inno_package_customization import safe_setup_basename

    pattern = '{name}-{version}-{bit}.exe'
    assert safe_setup_basename(pattern, 'Demo App', '1.0.0', 'x64') == 'Demo-App-1.0.0-64bit'
    assert safe_setup_basename(pattern, 'Demo', '1.0.0', 'x86') == 'Demo-1.0.0-32bit'
    assert safe_setup_basename(pattern, 'Demo', '1.0.0') == 'Demo-1.0.0-any'


def test_source_template_accepts_single_language_and_untasked_start_shortcut(tmp_path):
    source = sample(tmp_path)
    path = source / 'installer' / 'App.iss'
    original = path.read_text()
    original = '\n'.join(line for line in original.splitlines()
                         if 'Name: "en"' not in line and 'Name: "startmenuicon"' not in line)
    original = original.replace('; Tasks: startmenuicon', '')
    path.write_text(original)
    plan = discover(source, environment={})
    apply(source, plan, {'setup_language': 'en', 'desktop_shortcut': 'yes',
                         'start_shortcut': 'no', 'installation': 'program-files'}, {})
    result = path.read_text()
    assert 'MessagesFile: "compiler:Default.isl"' in result
    assert '{group}' not in result
    assert 'Tasks: desktopicon' in result
    assert 'PrivilegesRequired=admin' in result


def test_global_defaults_are_registered_without_duplicating_expert_stage():
    root=Path(__file__).resolve().parents[2]
    main=("\n".join((
    read_window_sources(contract_anchor(__file__)),
    (root/'src/ui/main_page_builders.py').read_text(encoding='utf-8'),
)))
    assert "install_package_defaults(self, tabs)" in main
    assert "package_global_defaults_refresh()" in main
    assert "'package_defaults'" in (root/'src/ui/package_global_defaults_panel.py').read_text(encoding='utf-8')
    assert "'expert-customize'" in (root/'src/packaging/navigation_structure.py').read_text(encoding='utf-8')


def test_inno_windows_numeric_file_version_follows_user_version(tmp_path):
    source=sample(tmp_path)
    path=source/'installer'/'App.iss'
    path.write_text(path.read_text().replace('AppVersion={#AppVersion}',
        'AppVersion={#AppVersion}\nVersionInfoVersion=1.2.4.0\nAppVerName=Example 1.2.4'))
    plan=discover(source,environment={})
    updated,env=retarget_release(source,plan,'3.6',{})
    text=path.read_text()
    assert updated['version']=='3.6'
    assert 'VersionInfoVersion=3.6.0.0' in text
    assert 'AppVerName=Example 3.6' in text
    assert env['RELEASE_VERSION']=='3.6'
