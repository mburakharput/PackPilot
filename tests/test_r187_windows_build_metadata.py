"""Regression tests for application-neutral source-owned Windows definitions."""
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from project_windows_payload import parse_contract, discover
from expert_recipe_preview import preview


def test_mixed_metadata_is_accepted_without_affecting_build_authority(tmp_path):
    payload = {'schema': 1, 'application': 'Example Desktop',
               'default_mode': 'auto', 'setup_generated': True,
               'executable': 'Example Desktop.exe'}
    contract = parse_contract(json.dumps(payload), neutral=True)
    assert contract['executable'] == 'Example Desktop.exe'
    assert contract['application'] == 'Example Desktop'
    assert contract['default_mode'] == 'auto'
    assert contract['setup_generated'] is True
    source = tmp_path / 'source'; source.mkdir()
    (source / 'windows-build.json').write_text(json.dumps(payload), encoding='utf-8')
    (source / 'build-windows.ps1').write_text('param([string]$Version)\n', encoding='utf-8')
    plan = discover(source)
    assert plan['script'] == source / 'build-windows.ps1'
    assert plan['executable'] == 'Example Desktop.exe'
    assert preview(source)['build'] == 'PackPilot Setup · build-windows.ps1'
    archive = tmp_path / 'source.zip'
    with ZipFile(archive, 'w') as zipfile:
        zipfile.write(source / 'build-windows.ps1', 'project/build-windows.ps1')
        zipfile.write(source / 'windows-build.json', 'project/windows-build.json')
    assert preview(archive)['build'] == 'PackPilot Setup · build-windows.ps1'


def test_legacy_simple_contract_and_nested_contract_still_work():
    assert parse_contract('{"executable":"MediAsist.exe"}', neutral=True)['executable'] == 'MediAsist.exe'
    legacy = {'windows_build': {'executable': 'Tool.exe', 'uninstall_data_files': []}}
    assert parse_contract(json.dumps(legacy))['executable'] == 'Tool.exe'
    assert parse_contract('{}') is None


@pytest.mark.parametrize('field,value', [
    ('schema', 2), ('schema', True), ('schema', '1'),
    ('application', []), ('application', ''),
    ('default_mode', '../run'), ('default_mode', 5),
    ('setup_generated', 'true'), ('setup_generated', 1),
    ('unexpected_command', 'powershell -enc ...'),
    ('executable', '../evil.exe'), ('executable', 'https://evil.exe'),
    ('executable', 'CON.exe'), ('executable', ' x.exe '),
])
def test_invalid_metadata_is_rejected(field, value):
    data = {'executable': 'Example.exe', field: value}
    with pytest.raises(ValueError):
        parse_contract(json.dumps(data), neutral=True)


def test_duplicate_keys_rejected():
    with pytest.raises(ValueError, match='yinelenen'):
        parse_contract('{"executable":"Good.exe","executable":"Bad.exe"}', neutral=True)


def test_setup_generated_does_not_skip_dist_or_exe_validation(tmp_path, monkeypatch):
    from project_windows_payload import build
    import shutil
    source = tmp_path / 'source'; source.mkdir()
    (source / 'build-windows.ps1').write_text('param([string]$Version)')
    (source / 'windows-build.json').write_text(json.dumps({
        'schema': 1, 'setup_generated': True, 'executable': 'Example.exe'}))
    plan = discover(source)
    monkeypatch.setattr(shutil, 'which', lambda n: n)
    with pytest.raises(ValueError, match='dist klasörünü üretmedi'):
        build(source, plan, '1.2.3', {}, run=lambda *a, **k: None)
