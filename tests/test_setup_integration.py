import pytest
from catalog import CATEGORIES, SELF_APP
from setup_integration import inspect, propose_new
from common_setup_template import SetupTemplateError

@pytest.mark.parametrize('slug', [slug for slug in CATEGORIES['Windows Uygulamaları'].values() if slug != SELF_APP])
def test_all_windows_apps_can_be_audited(tmp_path, slug):
    result = inspect(tmp_path, slug)
    assert result['slug'] == slug
    assert result['migration_requires_review']
    assert result['issues']

def test_preserve_existing_id_and_generate_non_destructive_draft(tmp_path):
    source = tmp_path / 'source'; source.mkdir()
    original = '[Setup]\nAppId={{OLD-STABLE-ID}}\nAppName=RunDows\n'
    (source / 'setup.iss').write_text(original, encoding='utf-8')
    target = tmp_path / 'draft.iss'
    result = propose_new(source, target, 'rundows', '0.9.33', 'RunDows.exe')
    assert 'AppId={{OLD-STABLE-ID}}' in target.read_text()
    assert (source / 'setup.iss').read_text() == original
    assert result['source_modified'] is False
    with pytest.raises(SetupTemplateError):
        propose_new(source, target, 'rundows', '0.9.33', 'RunDows.exe')

def test_reject_changed_id(tmp_path):
    (tmp_path/'one.iss').write_text('[Setup]\nAppId={{OLD-STABLE-ID}}\n')
    with pytest.raises(SetupTemplateError, match='AppId'):
        propose_new(tmp_path, tmp_path/'new.iss', 'rundows', '0.9.33', 'RunDows.exe', app_id='NEW-ID')

def test_no_guessing_identity(tmp_path):
    with pytest.raises(SetupTemplateError, match='AppId'):
        propose_new(tmp_path, tmp_path/'new.iss', 'mediasist', '1.0.0', 'MediAsist.exe')

def test_multiple_scripts_no_draft(tmp_path):
    (tmp_path/'a.iss').write_text('[Setup]\nAppId={{FIRST-ID}}\n')
    (tmp_path/'b.iss').write_text('[Setup]\nAppId={{SECOND-ID}}\n')
    with pytest.raises(SetupTemplateError, match='Birden fazla'):
        propose_new(tmp_path, tmp_path/'new.iss', 'rundows', '1.0', 'RunDows.exe')

def test_inno_dist_directory_rule_counts_as_exe_payload(tmp_path):
    (tmp_path / 'setup.iss').write_text('''[Setup]
AppId={{STABLE-ID}}
[Files]
Source: "..\\dist\\RunDows\\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs
[Tasks]
Name: desktopicon; Description: "Desktop"; Flags: unchecked
[Icons]
Name: "{autodesktop}\\RunDows"; Filename: "{app}\\RunDows.exe"; Tasks: desktopicon
''', encoding='utf-8')
    script = inspect(tmp_path, 'rundows')['scripts'][0]
    assert script['has_exe_file_rule']
    assert script['desktop_optional']


def test_desktop_shortcut_requires_both_task_and_icon(tmp_path):
    (tmp_path / 'setup.iss').write_text('''[Setup]
AppId=STABLE-ID
[Tasks]
Name: desktopicon; Flags: unchecked
[Icons]
Name: "{group}\\RunDows"; Filename: "{app}\\RunDows.exe"
''', encoding='utf-8')
    assert not inspect(tmp_path, 'rundows')['scripts'][0]['desktop_optional']
