import hashlib
import json

import pytest

from source_windows_recipe import approve, build, discover, retarget_release, target_version_argument


@pytest.fixture
def recipe_source(tmp_path):
    source = tmp_path.resolve()
    installer = source / 'installer'
    installer.mkdir()
    (installer / 'build-windows.ps1').write_text('Write-Output "Build"\n')
    (installer / 'Example.iss').write_text(
        '#define Product "Example App"\n'
        '[Setup]\nAppName={#Product}\nAppPublisher=Example\n'
        'AppVersion=2.1.0\nAppId={{7B3EA4F8-B6B6-45D5-AB29-9DE4F1E26518}\n'
        'OutputDir=..\\release\nOutputBaseFilename=Example-2.1.0\n')
    return source


def test_source_recipe_discovers_next_version_and_rejects_outside_output(recipe_source):
    plan = discover(recipe_source)
    assert plan['name'] == 'Example App'
    assert plan['artifact'] == 'release/Example-2.1.0.exe'
    spec = recipe_source / plan['installer']
    spec.write_text(spec.read_text().replace('2.1.0', '2.1.1'))
    assert discover(recipe_source)['artifact'] == 'release/Example-2.1.1.exe'
    spec.write_text(spec.read_text().replace('..\\release', '..\\..\\release'))
    with pytest.raises(ValueError, match='kaynak klasörünün içinde'):
        discover(recipe_source)


def test_source_recipe_requires_matching_approval(recipe_source):
    plan = discover(recipe_source)
    response = recipe_source / 'approval.json'
    fingerprint = 'source fingerprint'
    token = hashlib.sha256(json.dumps([plan, fingerprint], sort_keys=True).encode()).hexdigest()
    response.write_text(json.dumps({'recipe_approval': None}))
    with pytest.raises(ValueError, match='onaylanmadı'):
        approve(plan, fingerprint, response, lambda: None)
    response.write_text(json.dumps({'recipe_approval': token}))
    approve(plan, fingerprint, response, lambda: None)
    assert not response.exists()


def test_zip_keeps_installer_directory(recipe_source, tmp_path):
    from zipfile import ZipFile
    from generic_exe import unpack_project

    archive = tmp_path / 'sample.zip'
    work = tmp_path / 'work'
    work.mkdir()
    with ZipFile(archive, 'w') as z:
        for path in (recipe_source / 'installer').iterdir():
            z.write(path, 'wrapper/installer/' + path.name)
    plan = discover(unpack_project(archive, work))
    assert plan['script'] == 'installer/build-windows.ps1'
    assert plan['artifact'] == 'release/Example-2.1.0.exe'


def test_source_recipe_requires_fresh_exact_setup(recipe_source, monkeypatch):
    tools = {'PowerShell': 'powershell.exe', 'Inno Setup': 'C:/Inno/ISCC.exe'}
    checked = []
    monkeypatch.setattr('build_receipt.verify_windows_pe', checked.append)
    plan = discover(recipe_source)
    expected = recipe_source / plan['artifact']

    def run(command, cwd, **kwargs):
        assert command[-1] == str(recipe_source / plan['script'])
        assert cwd == recipe_source
        expected.parent.mkdir()
        expected.write_bytes(b'new setup')

    assert build(recipe_source, plan, {}, run=run, tools=tools) == expected
    assert checked == [expected]
    with pytest.raises(ValueError, match='taze'):
        build(recipe_source, plan, {}, run=run, tools=tools)


def test_version_change_requires_source_script_support(recipe_source):
    plan = discover(recipe_source)
    assert target_version_argument(recipe_source, plan, '2.1.0') is None
    with pytest.raises(ValueError, match='-Version'):
        target_version_argument(recipe_source, plan, '3.0.0')
    assert discover(recipe_source) == plan


@pytest.mark.parametrize('parameter', ['Version', 'PackPilotTargetVersion'])
def test_version_change_passes_target_and_checks_installer(recipe_source, monkeypatch, parameter):
    script = recipe_source / 'installer' / 'build-windows.ps1'
    script.write_text(f'param(\n    [string]${parameter}\n)\n')
    initial = discover(recipe_source, environment={})
    target = target_version_argument(recipe_source, initial, '3.0.0')
    plan, env = retarget_release(recipe_source, initial, target, {})
    artifact = recipe_source / plan['artifact']
    monkeypatch.setattr('source_windows_recipe._prepare_local_archive_snapshot', lambda *_: None)
    monkeypatch.setattr('build_receipt.verify_windows_pe', lambda _: None)
    verified = []
    monkeypatch.setattr('source_postbuild_bridge.verify_setup_version_information',
                        lambda path, recipe: verified.append((path, recipe['version'])))

    def run(command, cwd, **kwargs):
        assert command[-2:] == ['-' + parameter, '3.0.0']
        artifact.parent.mkdir()
        artifact.write_bytes(b'new setup')

    result = build(recipe_source, plan, env, run=run,
                   tools={'PowerShell': 'powershell.exe', 'Inno Setup': 'C:/Inno/ISCC.exe'},
                   package_version=target, target_version=target)
    assert result == artifact
    assert verified == [(artifact, '3.0.0')]


def test_preparation_hands_over_to_packpilot_compiler(recipe_source, monkeypatch):
    from inno_package_customization import apply

    script = recipe_source / 'installer' / 'build-windows.ps1'
    script_text = 'param(\n    [string]$PackPilotTargetVersion,\n    [switch]$PackPilotPrepareOnly\n)\n'
    script.write_text(script_text)
    initial = discover(recipe_source, environment={})
    target = target_version_argument(recipe_source, initial, '3.0.0')
    plan, env = retarget_release(recipe_source, initial, target, {})
    plan, env = apply(recipe_source, plan, {'setup_name': 'MySetup-{version}'}, env)
    assert script.read_text() == script_text
    artifact = recipe_source / plan['artifact']
    monkeypatch.setattr('build_receipt.verify_windows_pe', lambda _: None)
    monkeypatch.setattr('source_postbuild_bridge.verify_setup_version_information', lambda *_: None)
    commands = []

    def run(command, cwd, **kwargs):
        commands.append(command)
        if command[0] == 'ISCC.exe':
            from pathlib import Path
            compiled = Path(command[1])
            assert compiled.parent == script.parent
            assert compiled.name.startswith('packpilot-')
            assert 'OutputBaseFilename=MySetup-3.0.0' in compiled.read_text(encoding='utf-8')
            artifact.parent.mkdir()
            artifact.write_bytes(b'new setup')

    result = build(recipe_source, plan, env, run=run,
                   tools={'PowerShell': 'powershell.exe', 'Inno Setup': 'ISCC.exe'},
                   package_version=target, target_version=target)
    assert commands[0][-3:] == ['-PackPilotPrepareOnly', '-PackPilotTargetVersion', '3.0.0']
    assert commands[1][0] == 'ISCC.exe'
    assert result.name == 'MySetup-3.0.0.exe'


def test_customization_reuses_legacy_payload_without_changing_build_script(recipe_source, monkeypatch):
    from pathlib import Path
    from inno_package_customization import apply

    original = discover(recipe_source, environment={})
    script = recipe_source / original['script']
    template = recipe_source / original['installer']
    original_bytes = template.read_bytes()
    plan, env = apply(recipe_source, original, {'setup_name': 'SelectedSetup'}, {}, retarget_output=False)
    artifact = recipe_source / plan['artifact']
    monkeypatch.setattr('source_windows_recipe._prepare_local_archive_snapshot', lambda *_: None)
    monkeypatch.setattr('build_receipt.verify_windows_pe', lambda _: None)
    monkeypatch.setattr('source_postbuild_bridge.verify_setup_version_information', lambda *_: None)

    def run(command, cwd, **kwargs):
        if command[0] == 'powershell.exe':
            assert command[-1] == str(script)
            assert template.read_bytes() == original_bytes
            artifact.parent.mkdir()
            (artifact.parent / 'payload.txt').write_text('payload')
        else:
            assert (artifact.parent / 'payload.txt').is_file()
            assert 'OutputBaseFilename=SelectedSetup' in Path(command[1]).read_text()
            artifact.write_bytes(b'custom setup')

    result = build(recipe_source, plan, env, run=run,
                   tools={'PowerShell': 'powershell.exe', 'Inno Setup': 'ISCC.exe'},
                   original_installer=(original, original_bytes))
    assert result == artifact
    assert script.read_text() == 'Write-Output "Build"\n'


def test_env_driven_separate_installer_uses_packpilot_compiler(recipe_source, monkeypatch):
    from pathlib import Path

    installer = recipe_source / 'installer'
    (installer / 'build-windows.ps1').write_text('param([string]$Version)\n')
    (installer / 'build-setup.ps1').write_text('throw "PackPilot should compile the template"\n')
    (recipe_source / 'VERSION').write_text('2.1.0\n')
    template = installer / 'Example.iss'
    text = template.read_text()
    template.write_text('#define ReleaseVersion GetEnv("TEST_BUILD_VERSION")\n'
                        '#define SetupName GetEnv("TEST_SETUP_NAME")\n' +
                        text.replace('AppVersion=2.1.0', 'AppVersion={#ReleaseVersion}')
                            .replace('OutputBaseFilename=Example-2.1.0', 'OutputBaseFilename={#SetupName}'))
    original = discover(recipe_source, environment={})
    assert original['version'] == '2.1.0'
    assert original['separate_setup']
    target = target_version_argument(recipe_source, original, '3.0.0')
    plan, env = retarget_release(recipe_source, original, target, {})
    result = recipe_source / plan['artifact']
    monkeypatch.setattr('build_receipt.verify_windows_pe', lambda _: None)
    monkeypatch.setattr('source_postbuild_bridge.verify_setup_version_information', lambda *_: None)
    commands = []

    def run(command, cwd, *, env, timeout):
        commands.append(command)
        assert env['TEST_BUILD_VERSION'] == '3.0.0'
        if command[0] == 'ISCC.exe':
            assert 'AppVersion=3.0.0' in Path(command[1]).read_text()
            result.parent.mkdir()
            result.write_bytes(b'new setup')

    assert build(recipe_source, plan, env, run=run,
                 tools={'PowerShell': 'powershell.exe', 'Inno Setup': 'ISCC.exe'},
                 package_version=target, target_version=target) == result
    assert commands[0][-2:] == ['-Version', '3.0.0']
    assert commands[1][0] == 'ISCC.exe'
