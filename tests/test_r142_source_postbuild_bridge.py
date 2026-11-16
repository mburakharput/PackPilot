"""Independent local evidence when a source publisher looks for a stale Setup."""
import json
import subprocess
from pathlib import Path

import pytest
from source_windows_recipe import discover, retarget_release, retarget_identity, build
from source_postbuild_bridge import reconcile_output_path_failure


def fixture_project(tmp_path, app='Sample Tool'):
    installer = tmp_path / 'installer'
    installer.mkdir()
    (installer / 'build-windows.ps1').write_text(
        "$Version = '2.3.0'\n$Expected = \"Sample-Setup-$Version.exe\"\n"
        "throw 'Setup EXE was not produced; release evidence cannot be created.'\n",
        encoding='utf-8')
    (installer / 'Sample.iss').write_text(
        '[Setup]\nAppName=' + app + '\nAppPublisher=Publisher\nAppVersion=2.3.0\n'
        'AppId={{01234567-89ab-cdef-0123-456789abcdef}\n'
        'OutputDir=..\\release\nOutputBaseFilename=Sample-Setup-2.3.0\n', encoding='utf-8')
    old = discover(tmp_path, environment={})
    plan, changes = retarget_release(tmp_path, old, '4.2.0', {})
    plan = retarget_identity(tmp_path, plan, app, 'Publisher', changes)
    assert plan['source_artifact'] == 'release/Sample-Setup-2.3.0.exe'
    return plan


def observed_log(tmp_path, *, final='Sample-Setup-4.2.0.exe', old='Sample-Setup-2.3.0.exe'):
    return [
        'Successful compile (37,922 sec). Resulting Setup program filename is:',
        str(tmp_path / 'release' / final),
        'Windows installer: ' + str(tmp_path / 'release' / old),
        'Setup EXE was not produced; release evidence cannot be created.',
        'At installer/build-windows.ps1:237 char:3',
    ]


def test_exact_dynamic_output_mismatch_reconciled(tmp_path, monkeypatch, capsys):
    plan = fixture_project(tmp_path)
    target = tmp_path / plan['artifact']
    monkeypatch.setattr('source_postbuild_bridge.verify_windows_pe', lambda _: None)
    monkeypatch.setattr('source_postbuild_bridge.verify_setup_version_information', lambda *a: {})
    monkeypatch.setattr('build_receipt.verify_windows_pe', lambda _: None)
    def run(command, cwd, **kwargs):
        target.parent.mkdir()
        target.write_bytes(b'PE fixture')
        error = subprocess.CalledProcessError(1, command)
        error.packpilot_lines = observed_log(tmp_path)
        raise error
    assert build(tmp_path, plan, {}, run=run,
                 tools={'PowerShell':'powershell.exe', 'Inno Setup':'C:/Inno/ISCC.exe'},
                 package_version='4.2.0') == target
    output = capsys.readouterr().out
    assert 'SOURCE_POSTBUILD_RECONCILED=' in output
    payload = json.loads(output.split('SOURCE_POSTBUILD_RECONCILED=')[1].splitlines()[0])
    assert payload['source_script_exit_code'] == 1
    assert payload['signed'] is False and payload['published'] is False
    assert payload['release_eligible'] is False
    assert 'SOURCE_RECIPE_SETUP_VERIFIED=' in output


@pytest.mark.parametrize('kwargs', [
    {'exit_code': 2}, {'old': 'SomeOther-2.3.0.exe'},
    {'final': 'Random-4.2.0.exe'}, {'no_error': True},
    {'no_compiler': True},
])
def test_other_failures_never_reconciled(tmp_path, monkeypatch, kwargs):
    plan = fixture_project(tmp_path)
    target = tmp_path / plan['artifact']
    target.parent.mkdir()
    target.write_bytes(b'PE fixture')
    monkeypatch.setattr('source_postbuild_bridge.verify_windows_pe', lambda _: None)
    monkeypatch.setattr('source_postbuild_bridge.verify_setup_version_information', lambda *a: {})
    lines = observed_log(tmp_path, final=kwargs.get('final', 'Sample-Setup-4.2.0.exe'),
                         old=kwargs.get('old', 'Sample-Setup-2.3.0.exe'))
    if kwargs.get('no_error'):
        lines.pop(3)
    if kwargs.get('no_compiler'):
        lines = lines[2:]
    with pytest.raises(ValueError):
        reconcile_output_path_failure(tmp_path, plan, target, lines,
                                      exit_code=kwargs.get('exit_code', 1))


def test_no_log_reconciliation_preserves_original_error(tmp_path, monkeypatch):
    plan = fixture_project(tmp_path)
    target = tmp_path / plan['artifact']
    monkeypatch.setattr('build_receipt.verify_windows_pe', lambda _: None)
    def run(command, cwd, **kwargs):
        target.parent.mkdir()
        target.write_bytes(b'fake')
        raise subprocess.CalledProcessError(1, command)
    with pytest.raises(subprocess.CalledProcessError):
        build(tmp_path, plan, {}, run=run,
              tools={'PowerShell':'powershell.exe', 'Inno Setup':'C:/Inno/ISCC.exe'},
              package_version='4.2.0')


def test_retarget_provenance_survives_installer_customization(tmp_path):
    from inno_package_customization import apply
    plan = fixture_project(tmp_path)
    updated, _ = apply(tmp_path, plan, {'setup_name': 'Different-{version}.exe'}, {})
    assert updated['source_artifact'] == 'release/Sample-Setup-2.3.0.exe'
    assert updated['release_target_version'] == '4.2.0'


def test_inno_macro_resource_versions_are_retargeted(tmp_path):
    folder = tmp_path / 'installer'; folder.mkdir()
    (folder / 'build-windows.ps1').write_text("Write-Output 'Build'\n")
    (folder / 'Example.iss').write_text(
        '#define AppVersion "3.1.0"\n'
        '[Setup]\nAppName=Example\nAppPublisher=Company\n'
        'AppVersion={#AppVersion}\nAppVerName=Example {#AppVersion}\n'
        'VersionInfoProductVersion={#AppVersion}\n'
        'OutputDir=..\\release\nOutputBaseFilename=Example-3.1.0\n')
    plan, _ = retarget_release(tmp_path, discover(tmp_path), '4.2.0')
    setup = (folder / 'Example.iss').read_text()
    assert 'VersionInfoProductVersion=4.2.0.0' in setup
    assert 'AppVerName=Example 4.2.0' in setup
    assert plan['version'] == '4.2.0'


def test_actual_pe_version_and_publisher_are_checked(monkeypatch, tmp_path):
    import sys
    import types
    from source_postbuild_bridge import verify_setup_version_information
    class Table:
        entries = {b'ProductVersion': b'5.0.0.0', b'ProductName': b'Sample Tool',
                   b'CompanyName': b'Publisher'}
    class Item:
        Key = b'StringFileInfo'
        StringTable = [Table()]
    class FakePE:
        FileInfo = [[Item()]]
        def __init__(self, *args, **kwargs): pass
        def close(self): pass
    monkeypatch.setitem(sys.modules, 'pefile', types.SimpleNamespace(PE=FakePE))
    plan = {'version':'5.0.0', 'name':'Sample Tool', 'publisher':'Publisher'}
    assert verify_setup_version_information(tmp_path/'a.exe', plan)['productversion'] == '5.0.0.0'
    for broken in ({**plan, 'version':'4.0.0'}, {**plan, 'publisher':'Other'},
                   {**plan, 'name':'Other'}):
        with pytest.raises(ValueError):
            verify_setup_version_information(tmp_path/'a.exe', broken)
