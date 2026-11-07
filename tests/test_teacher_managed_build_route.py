import json
from pathlib import Path

import pytest

from common_local_build import plan
from application_profiles import build_command
from artifact_guard import resolve_candidate
from windows_artifact_check import release_version
import application_profiles
import profile_build_cli
from workflow import commands
from build_receipt import receipt, verify_receipt
from windows_output_stage import stage


def _teacher_source(root, *, builder_version='1.0.1', installer_version='1.0.1'):
    (root / 'package.json').write_text(json.dumps({'name': 'ogretmen-asistani', 'version': '0.1.0'}))
    (root / 'package-lock.json').write_text('{}')
    (root / '.github' / 'workflows').mkdir(parents=True)
    (root / '.github' / 'workflows' / 'windows-candidate.yml').write_text('name: candidate')
    desktop = root / 'desktop'
    desktop.mkdir()
    (desktop / 'build-windows.ps1').write_text(f'$version = "{builder_version}"')
    (desktop / 'setup.iss').write_text(f'#define AppVersion "{installer_version}"')


def _public_config(monkeypatch):
    monkeypatch.setenv('NEXT_PUBLIC_SUPABASE_URL', 'https://project.supabase.co')
    monkeypatch.setenv('NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY', 'sb_publishable_example')


def test_teacher_build_plan_routes_to_existing_windows_builder(tmp_path, monkeypatch):
    _teacher_source(tmp_path)
    _public_config(monkeypatch)
    command = build_command('ogretmen-asistani', tmp_path, '1.0.1',
                            platform='win32', which=lambda name: 'C:/Windows/powershell.exe',
                            environ={'NEXT_PUBLIC_SUPABASE_URL': 'https://project.supabase.co',
                                     'NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY': 'sb_publishable_example'})
    assert command == ['C:/Windows/powershell.exe', '-NoProfile', '-ExecutionPolicy',
                       'Bypass', '-File', str(tmp_path / 'desktop' / 'build-windows.ps1')]


def test_common_local_build_uses_profile_command(monkeypatch, tmp_path):
    _teacher_source(tmp_path)
    _public_config(monkeypatch)
    command = plan(tmp_path, 'ogretmen-asistani', '1.0.1', tmp_path / 'unused-output')
    assert command[-1].endswith('desktop\\build-windows.ps1')


def test_teacher_build_route_fails_closed_without_public_runtime_config(tmp_path, monkeypatch):
    _teacher_source(tmp_path)
    monkeypatch.delenv('NEXT_PUBLIC_SUPABASE_URL', raising=False)
    monkeypatch.delenv('NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY', raising=False)
    with pytest.raises(ValueError, match='NEXT_PUBLIC_SUPABASE_URL'):
        plan(tmp_path, 'ogretmen-asistani', '1.0.1', tmp_path / 'unused-output')


def test_teacher_build_route_rejects_version_disagreement(tmp_path, monkeypatch):
    _teacher_source(tmp_path, builder_version='1.0.2')
    _public_config(monkeypatch)
    with pytest.raises(ValueError, match='sürüm veya Windows kurulum tarifi uyuşmuyor'):
        plan(tmp_path, 'ogretmen-asistani', '1.0.1', tmp_path / 'unused-output')


def test_single_click_workflow_uses_same_teacher_candidate_builder(tmp_path, monkeypatch):
    monkeypatch.setattr(application_profiles, 'build_command',
                        lambda app, source, version: ['powershell.exe', '-File',
                                                       str(Path(source) / 'desktop' / 'build-windows.ps1')])
    stages = commands('ogretmen-asistani', tmp_path / 'checkout',
                      expected_version='1.0.1', package=True)
    assert stages[-2][0] == 'Uygulama testlerini çalıştır'
    assert stages[-2][1][1].endswith('profile_test_cli.py')
    assert stages[-1][1][1].endswith('profile_build_cli.py')
    assert stages[-1][1][-2:] == ['--expected-version', '1.0.1']


def test_profile_build_cli_resolves_recipe_only_after_source_exists(tmp_path, monkeypatch):
    _teacher_source(tmp_path)
    _public_config(monkeypatch)
    iscc = tmp_path / 'Inno Setup 6' / 'ISCC.exe'
    iscc.parent.mkdir()
    iscc.write_bytes(b'test tool placeholder; never executed')
    monkeypatch.setattr(profile_build_cli, '_find_inno_setup', lambda **_: iscc)
    seen = []

    def runner(command, **kwargs):
        seen.append((command, kwargs))
        return type('Result', (), {'returncode': 0})()

    assert profile_build_cli.execute('ogretmen-asistani', tmp_path, '1.0.1', runner=runner) == 0
    assert seen[0][0][1:4] == ['-NoProfile', '-ExecutionPolicy', 'Bypass']
    assert seen[0][0][4] == '-Command'
    assert 'desktop\\build-windows.ps1' in seen[0][0][5]
    assert 'ProgramFiles' in seen[0][0][5]
    assert seen[0][1]['env']['NEXT_PUBLIC_APP_VERSION'] == '1.0.1'
    assert seen[0][1]['env']['NEXT_TELEMETRY_DISABLED'] == '1'


def test_profile_build_cli_finds_per_user_inno_setup(tmp_path):
    from profile_build_cli import _find_inno_setup
    install = tmp_path / 'Programs' / 'Inno Setup 6'
    install.mkdir(parents=True)
    compiler = install / 'ISCC.exe'
    compiler.write_bytes(b'')
    found = _find_inno_setup(which=lambda _: None, environ={'LOCALAPPDATA': str(tmp_path)})
    assert found == compiler


def test_powershell_wrapper_quotes_inno_root_and_script_path(tmp_path):
    from profile_build_cli import _powershell_command
    compiler = tmp_path / "Program's Files" / 'Inno Setup 6' / 'ISCC.exe'
    compiler.parent.mkdir(parents=True)
    compiler.write_text('')
    builder = tmp_path / "Teacher's Source" / 'desktop' / 'build-windows.ps1'
    builder.parent.mkdir(parents=True)
    builder.write_text('')
    command = ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(builder)]
    wrapped = _powershell_command(command, compiler)
    assert wrapped[4] == '-Command'
    assert "Program''s Files" in wrapped[5]
    assert "Teacher''s Source" in wrapped[5]


def test_teacher_installer_has_exact_managed_output_identity(tmp_path):
    candidate = resolve_candidate(tmp_path, 'ogretmen-asistani', '1.0.1')
    assert candidate == tmp_path / 'release' / 'OgretmenAsistani-1.0.1-Setup-x64.exe'


def test_teacher_installer_can_use_shared_windows_receipt_and_output_staging(tmp_path):
    candidate = resolve_candidate(tmp_path, 'ogretmen-asistani', '1.0.1')
    candidate.parent.mkdir()
    pe = bytearray(256)
    pe[:2] = b'MZ'
    pe[60:64] = (128).to_bytes(4, 'little')
    pe[128:132] = b'PE\x00\x00'
    candidate.write_bytes(pe)
    data = receipt(candidate, 'ogretmen-asistani', '1.0.1', kind='windows')
    staged, staged_receipt = stage(candidate, tmp_path / 'managed-output',
                                   'ogretmen-asistani', '1.0.1')
    assert staged.name == candidate.name
    assert verify_receipt(staged, staged_receipt)['sha256'] == data['sha256']


def test_teacher_release_version_comes_from_builder_and_inno_recipe(tmp_path):
    _teacher_source(tmp_path)
    assert release_version(tmp_path, 'ogretmen-asistani') == '1.0.1'


def test_teacher_version_conflict_blocks_output_snapshot(tmp_path):
    _teacher_source(tmp_path, installer_version='1.0.2')
    with pytest.raises(ValueError, match='builder ve Inno sürümleri uyuşmuyor'):
        release_version(tmp_path, 'ogretmen-asistani')

def test_teacher_build_reports_both_missing_configuration_names_without_values(tmp_path):
    _teacher_source(tmp_path)
    with pytest.raises(ValueError) as error:
        build_command('ogretmen-asistani', tmp_path, '1.0.1', platform='win32',
                      environ={})
    message = str(error.value)
    assert 'NEXT_PUBLIC_SUPABASE_URL' in message
    assert 'NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY' in message
    assert 'service_role' in message


def test_teacher_build_reports_invalid_public_url_without_reflecting_values(tmp_path):
    _teacher_source(tmp_path)
    unsafe_url = 'https://example.supabase.co/rest/v1?token=never-echo-this'
    with pytest.raises(ValueError) as error:
        build_command('ogretmen-asistani', tmp_path, '1.0.1', platform='win32',
                      environ={'NEXT_PUBLIC_SUPABASE_URL': unsafe_url,
                               'NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY': 'sb_publishable_example'})
    assert 'NEXT_PUBLIC_SUPABASE_URL' in str(error.value)
    assert 'never-echo-this' not in str(error.value)


def test_teacher_build_rejects_secret_key_without_reflecting_it(tmp_path):
    _teacher_source(tmp_path)
    with pytest.raises(ValueError) as error:
        build_command('ogretmen-asistani', tmp_path, '1.0.1', platform='win32',
                      environ={'NEXT_PUBLIC_SUPABASE_URL': 'https://project.supabase.co',
                               'NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY': 'sb_secret_DO-NOT-ECHO'})
    assert 'NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY' in str(error.value)
    assert 'DO-NOT-ECHO' not in str(error.value)
