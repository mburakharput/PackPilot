"""Expert source selection discovers recipes; Test/Build needs no extra dialog."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_builder_sources, read_window_sources
import json
from pathlib import Path
from zipfile import ZipFile
import pytest

from expert_recipe_preview import preview

ROOT = Path(__file__).resolve().parents[2]


def test_uncatalogued_folder_discovers_build_and_test(tmp_path):
    installer = tmp_path / 'installer'
    installer.mkdir()
    (installer / 'build-windows.ps1').write_text('Write-Host "build"', encoding='utf-8')
    (installer / 'App.iss').write_text('[Setup]\nAppName=Demo\nAppVersion=1.0\n'
                                        'OutputDir=../dist\nOutputBaseFilename=DemoSetup\n', encoding='utf-8')
    tests = tmp_path / 'tests'
    tests.mkdir()
    (tests / 'test_example.py').write_text('def test_ok(): assert True', encoding='utf-8')
    facts = preview(tmp_path)
    assert 'installer/build-windows.ps1' in facts['build']
    assert facts['tests'] == 'pytest'
    assert facts['version_editable'] is False
    assert facts['source_version'] == '1.0'


def test_version_parameter_and_default_discovered_without_running_script(tmp_path):
    script = tmp_path / 'build-windows.ps1'
    script.write_text("""[CmdletBinding()]
param([Parameter(Mandatory=$false)][string]$Version = '2.3.4', [switch]$Clean)
throw 'never execute this'
""", encoding='utf-8')
    facts = preview(tmp_path)
    assert facts['version_editable'] is True
    assert facts['source_version'] == '2.3.4'


def test_zip_discovers_without_extracting_or_executing(tmp_path):
    archive = tmp_path / 'application.zip'
    with ZipFile(archive, 'w') as zipfile:
        zipfile.writestr('Application/installer/build-windows.ps1', 'throw "must not execute"')
        zipfile.writestr('Application/installer/App.iss', '[Setup]\nAppName=Example\n')
        zipfile.writestr('Application/tests/test_demo.py', 'def test_ok(): assert True')
    result = preview(archive)
    assert 'Windows Setup' in result['build']
    assert 'Python · pytest' == result['tests']
    assert result['version_editable'] is False
    assert not (tmp_path / 'Application').exists()


def test_windows_zip_separators_normalize_without_hiding_unsafe_paths(tmp_path):
    from generic_exe import unpack_project, validate_zip_inventory

    archive = tmp_path / 'windows.zip'
    with ZipFile(archive, 'w') as output:
        output.writestr('Demo/build-windows.ps1', 'param([string]$Version)')
        output.writestr('Demo/assets/icon.ico', 'icon')
    raw = archive.read_bytes().replace(b'Demo/assets/icon.ico', b'Demo\\assets/icon.ico')
    archive.write_bytes(raw)
    assert preview(archive)['version_editable'] is True
    work = tmp_path / 'work'
    work.mkdir()
    assert (unpack_project(archive, work) / 'assets' / 'icon.ico').read_text() == 'icon'

    for names in (('safe/a.txt', 'safe|a.txt'), ('..|a.txt',)):
        with ZipFile(archive, 'w') as output:
            for name in names:
                output.writestr(name, 'test')
        raw = archive.read_bytes()
        for name in names:
            raw = raw.replace(name.encode(), name.replace('|', '\\').encode())
        archive.write_bytes(raw)
        with ZipFile(archive) as source, pytest.raises(ValueError):
            validate_zip_inventory(source)


def test_expert_test_click_launches_without_secondary_question():
    code = read_window_sources(contract_anchor(__file__))
    body = code.split('    def _run_expert_action(self, action):', 1)[1].split('    def _check_expert_source(', 1)[0]
    assert 'QMessageBox.question(' not in body
    assert "'--test-only', '--authorized'" in body


def test_build_uses_source_snapshot_without_secondary_prompt():
    code = read_builder_sources(contract_anchor(__file__))
    assert 'approve(custom_recipe,' not in code
    assert 'if _source_fingerprint(current_files) != source_hash:' in code
    assert 'SOURCE_RECIPE_DISCOVERED=' in code


def test_profile_preview_is_read_only_and_connected():
    code = (ROOT / 'src/packaging/expert_project_profile.py').read_text(encoding='utf-8')
    assert 'from expert_recipe_preview import preview' in code
    assert "data['_discovered_build_plan'] = recipe['build']" in code
    actions = (ROOT / 'src/packaging/expert_profile_actions.py').read_text(encoding='utf-8')
    assert "self._expert_detected_profile[key] = detected[key]" in actions
