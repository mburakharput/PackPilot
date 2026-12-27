"""Source-owned Windows recipes must work without any catalog registration."""
from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_builder_sources
import hashlib
import json
from pathlib import Path

import pytest

from source_windows_recipe import discover, approve, build


def _source(root, name='UnknownProject', version='4.2.7'):
    folder = root / 'installer'
    folder.mkdir(parents=True)
    (folder / 'build-windows.ps1').write_text('Write-Output "build fixture"\n', encoding='utf-8')
    (folder / 'Setup.iss').write_text(
        '#define DisplayName "' + name + '"\n'
        '#define AppVersion "' + version + '"\n'
        '[Setup]\nAppName={#DisplayName}\nAppPublisher=Example Labs\n'
        'AppVersion={#AppVersion}\nAppId={{7B3EA4F8-B6B6-45D5-AB29-9DE4F1E26518}\n'
        'OutputDir=..\\release\nOutputBaseFilename=' + name + '-Setup-{#AppVersion}\n',
        encoding='utf-8')
    return root


def test_uncatalogued_source_discovers_literal_macros_and_fingerprints(tmp_path):
    root = _source(tmp_path)
    plan = discover(root)
    assert plan['name'] == 'UnknownProject'
    assert plan['version'] == '4.2.7'
    assert plan['artifact'] == 'release/UnknownProject-Setup-4.2.7.exe'
    assert all(len(digest) == 64 for digest in plan['recipe_sha256'].values())
    assert set(plan['recipe_sha256']) == {'installer/build-windows.ps1', 'installer/Setup.iss'}


def test_new_source_version_is_discovered_without_packpilot_code_edits(tmp_path):
    root = _source(tmp_path, 'Unregistered', '9.8.3')
    assert discover(root)['artifact'] == 'release/Unregistered-Setup-9.8.3.exe'
    spec = root / 'installer' / 'Setup.iss'
    spec.write_text(spec.read_text().replace('9.8.3', '9.8.4'), encoding='utf-8')
    assert discover(root)['version'] == '9.8.4'
    assert discover(root)['artifact'] == 'release/Unregistered-Setup-9.8.4.exe'


def test_dynamic_inno_functions_are_not_evaluated(tmp_path):
    root = _source(tmp_path)
    spec = root / 'installer' / 'Setup.iss'
    spec.write_text(spec.read_text().replace('UnknownProject-Setup-{#AppVersion}',
                                             'UnknownProject-{#GetVersionFromBinary}'), encoding='utf-8')
    with pytest.raises(ValueError, match='dinamik Inno makrosu'):
        discover(root)


def test_approved_recipe_tampering_rejected_before_process_launch(tmp_path):
    root = _source(tmp_path)
    plan = discover(root)
    script = root / plan['script']
    script.write_text('Write-Output "modified after approval"', encoding='utf-8')
    called = []
    with pytest.raises(ValueError, match='derleme tarifi değişti'):
        build(root, plan, {}, run=lambda *a, **kw: called.append(a),
              tools={'PowerShell': 'powershell.exe', 'Inno Setup': 'C:/ISCC.exe'})
    assert not called


def test_composite_sources_use_generic_route_before_legacy_special_cases():
    code = read_builder_sources(contract_anchor(__file__))
    assert "if args.package_format in ('setup', 'auto') and not is_portable_mode else None" in code
    assert "if not (reviewed_suite or test_only)" not in code
    assert "if profile.get('composite') and not (test_only or custom_recipe or payload_recipe):" in code
    assert "windows_suite = bool(profile.get('composite'))" not in code
    assert 'SOURCE_RECIPE_DISCOVERED=' in code
