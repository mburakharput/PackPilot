"""Target 0.1.2 from 0.1.0: no Windows compiler is executed by these tests."""
import copy
import json
import shutil
import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from rust_release_version import prepare
from project_windows_payload import discover_rust, build
from tests.fixtures.pe_structure_fixture import structured_pe


def write(root, name, value):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(value if isinstance(value, bytes) else value.encode())
    return p


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file()}


def tauri(root, *, layout='desktop-next', script=None, v1=False):
    app = root / layout
    write(app, 'src-tauri/Cargo.toml', '[package]\nname="sample"\nversion="0.1.0"\nedition="2021"\n[dependencies]\ntauri="' + ('1' if v1 else '2') + '"\n[features]\ncustom-protocol=["tauri/custom-protocol"]\n')
    write(app, 'src-tauri/Cargo.lock', 'version = 3\n\n[[package]]\nname = "sample"\nversion = "0.1.0"\ndependencies = ["tauri"]\n\n[[package]]\nname = "tauri"\nversion = "0.1.0"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\nchecksum = "' + 'a'*64 + '"\n')
    write(app, 'src-tauri/src/main.rs', 'fn main(){}')
    cfg = {'productName': 'Sample', 'version': '0.1.0', 'identifier': 'com.example.sample', 'build': {'beforeBuildCommand': 'npm run build', 'frontendDist': '../dist'}}
    if v1:
        cfg = {'package': {'productName': 'Sample', 'version': '0.1.0'}, 'build': {'beforeBuildCommand': 'npm run build', 'distDir': '../dist'}, 'tauri': {'bundle': {'identifier': 'com.example.sample'}}}
    write(app, 'src-tauri/tauri.conf.json', json.dumps(cfg))
    write(app, 'package.json', json.dumps({'name': 'sample-ui', 'version': '0.1.0', 'scripts': {'build': 'vite build', 'test': 'vitest run'}, 'dependencies': {'helper': '0.1.0'}}))
    write(app, 'package-lock.json', json.dumps({'name': 'sample-ui', 'version': '0.1.0', 'lockfileVersion': 3, 'packages': {'': {'name': 'sample-ui', 'version': '0.1.0', 'dependencies': {'helper': '0.1.0'}}, 'node_modules/helper': {'version': '0.1.0', 'integrity': 'fixture'}}}))
    write(root, 'README.md', '0.1.0 is historical documentation; do not edit')
    if script:
        write(root, script, '[CmdletBinding()]\nparam([string]$Version="0.1.0", [switch]$SkipInstaller, [string]$UpdateRepository)\nWrite-Host $Version\n')
    return root


@pytest.mark.parametrize('v1', [False, True])
def test_native_fallback_changes_only_five_files_in_private_copy(tmp_path, v1):
    original = tauri(tmp_path / 'original', v1=v1)
    before = snapshot(original)
    private = tmp_path / 'work' / 'source'
    shutil.copytree(original, private)
    proof = prepare(private, '0.1.2')
    assert proof['source_version'] == '0.1.0'
    assert proof['target_version'] == '0.1.2'
    app = private / 'desktop-next'
    assert len(proof['files']) == 5
    assert tomllib.loads((app/'src-tauri/Cargo.toml').read_text())['package']['version'] == '0.1.2'
    packages = tomllib.loads((app/'src-tauri/Cargo.lock').read_text())['package']
    assert packages[0]['version'] == '0.1.2'
    assert packages[1]['version'] == '0.1.0' and packages[1]['checksum'] == 'a'*64
    config = json.loads((app/'src-tauri/tauri.conf.json').read_text())
    assert (config['package'] if v1 else config)['version'] == '0.1.2'
    lock = json.loads((app/'package-lock.json').read_text())
    assert lock['version'] == lock['packages']['']['version'] == '0.1.2'
    assert lock['packages']['node_modules/helper']['version'] == '0.1.0'
    assert json.loads((app/'package.json').read_text())['version'] == '0.1.2'
    assert snapshot(original) == before
    assert set(proof['files']) == {k for k, v in snapshot(private).items() if v != before[k]}
    assert not prepare(private, '0.1.2')['files']
    from rust_windows_adapter import declared_version
    assert declared_version(private) == '0.1.2'


@pytest.mark.parametrize('script', ['build-windows.ps1', 'desktop-next/build-windows.ps1', 'desktop-next/packaging/build-rust-windows.ps1'])
@pytest.mark.parametrize('portable', [True, False])
def test_dynamic_script_arguments_and_output_versions(tmp_path, monkeypatch, script, portable):
    root = tauri(tmp_path/'source', script=script)
    plan = discover_rust(root)
    assert plan['script'] == root/script
    assert plan['version_parameter'] == 'Version'
    assert plan['update_repository_parameter'] == 'UpdateRepository'
    prepare(root, '0.1.2')
    monkeypatch.setattr('shutil.which', lambda name: 'powershell.exe' if name == 'powershell.exe' else None)
    commands, checked = [], []
    def run(command, cwd, **kw):
        commands.append(command)
        assert cwd == root
        write(root, 'desktop-next/release/dist/Sample.exe', structured_pe())
        write(root, 'desktop-next/release/dist/assets/runtime.dat', b'runtime')
        if not portable:
            write(root, 'desktop-next/release/Sample-Setup.exe', structured_pe())
    def verify(path, plan, *, app_executable=False):
        checked.append((path.name, plan['version'], app_executable))
    monkeypatch.setattr('source_postbuild_bridge.verify_setup_version_information', verify)
    repo = {'id': 123, 'repository': 'owner/renamed-releases', 'private': False}
    exe, folder = build(root, plan, '0.1.2', {}, run=run, portable_only=portable, update_repository=repo)
    command = commands[0]
    assert command[command.index('-File')+1] == str(root/script)
    assert command[command.index('-Version')+1] == '0.1.2'
    assert ('-SkipInstaller' in command) is portable
    assert command[command.index('-UpdateRepository')+1] == repo['repository']
    assert ('Sample.exe', '0.1.2', True) in checked
    if portable:
        assert exe.name == 'Sample.exe' and (folder/'assets/runtime.dat').is_file()
    else:
        assert exe.name == 'Sample-Setup.exe' and ('Sample-Setup.exe', '0.1.2', False) in checked


def test_source_script_cannot_mask_old_or_missing_application_version(tmp_path, monkeypatch):
    root = tauri(tmp_path/'source', script='desktop-next/build-windows.ps1')
    prepare(root, '0.1.2')
    plan = discover_rust(root)
    monkeypatch.setattr('shutil.which', lambda _: 'powershell.exe')
    class FakePE:
        def __init__(self, path, **kwargs):
            # Setup is correct, application is old. The verifier must inspect
            # the application itself rather than trusting Setup or its filename.
            self.FileInfo = [[SimpleNamespace(Key=b'StringFileInfo', StringTable=[SimpleNamespace(entries={b'ProductVersion': b'0.1.0' if Path(path).name == 'Sample.exe' else b'0.1.2'})])]]
        def close(self): pass
    monkeypatch.setitem(sys.modules, 'pefile', SimpleNamespace(PE=FakePE))
    def run(command, cwd, **kw):
        write(root, 'desktop-next/release/dist/Sample.exe', structured_pe())
        write(root, 'desktop-next/release/Sample-Setup.exe', structured_pe())
    with pytest.raises(ValueError, match='Uygulama EXE sürümü hedefle uyuşmuyor'):
        build(root, plan, '0.1.2', {}, run=run)


def test_version_only_in_comment_is_not_a_dynamic_script(tmp_path):
    root = tauri(tmp_path/'source')
    write(root, 'build-windows.ps1', '# -Version\nparam([switch]$SkipInstaller)\n')
    assert discover_rust(root) is None


def test_lock_failure_does_not_partially_edit(tmp_path):
    root = tauri(tmp_path/'source')
    write(root, 'desktop-next/src-tauri/Cargo.lock', 'version=3\n')
    before = snapshot(root)
    with pytest.raises(ValueError, match='Cargo.lock'):
        prepare(root, '0.1.2')
    assert snapshot(root) == before


def test_workspace_only_selected_member_changes(tmp_path):
    root = tmp_path/'source'
    write(root, 'Cargo.toml', '[workspace]\nmembers=["apps/a", "apps/b"]\n[workspace.package]\nversion="0.1.0"\n')
    for name in ('a', 'b'):
        write(root, f'apps/{name}/Cargo.toml', f'[package]\nname="{name}"\nversion.workspace=true\n')
        write(root, f'apps/{name}/src/main.rs', 'fn main(){}')
    write(root, 'Cargo.lock', 'version=3\n\n[[package]]\nname="a"\nversion="0.1.0"\n\n[[package]]\nname="b"\nversion="0.1.0"\ndependencies=["a 0.1.0"]\n')
    proof = prepare(root, '0.1.2', 'apps/a/Cargo.toml#a')
    assert set(proof['files']) == {'apps/a/Cargo.toml', 'Cargo.lock'}
    assert tomllib.loads((root/'apps/a/Cargo.toml').read_text())['package']['version'] == '0.1.2'
    assert tomllib.loads((root/'apps/b/Cargo.toml').read_text())['package']['version'] == {'workspace': True}
    assert tomllib.loads((root/'Cargo.lock').read_text())['package'][1]['dependencies'] == ['a 0.1.2']


def test_repository_resolved_from_id_not_old_name(tmp_path):
    from release_config_binding import current_target
    path = write(tmp_path, 'release-center.json', json.dumps({'schema': 1, 'default_public_repository': 'owner/old-name', 'default_repository_id': 123, 'applications': {}}))
    ids = []
    def resolve(repo_id):
        ids.append(repo_id)
        return {'id': repo_id, 'repository': 'owner/renamed', 'private': False}
    assert current_target(path, resolver=resolve)['repository'] == 'owner/renamed'
    assert ids == [123]
    with pytest.raises(ValueError, match='aynı olamaz'):
        current_target(path, source_repository='owner/renamed', resolver=resolve)


def test_no_script_native_pipeline_checks_version_before_branding(tmp_path, monkeypatch):
    import generic_exe
    import generic_build_plan
    import generic_windows_setup
    import native_metadata
    from packpilot_core.adapters import planned_builder
    root = tauri(tmp_path/'source', layout='')
    transform = prepare(root, '0.1.2')
    work = tmp_path/'work'; work.mkdir()
    calls = []
    monkeypatch.setattr(generic_build_plan, 'check_plan_tools', lambda plan: {'ready': True, 'found': [], 'missing': []})
    monkeypatch.setattr(generic_windows_setup, 'installer_compiler', lambda _: None)
    monkeypatch.setattr(planned_builder, '_managed_prebuild_tests', lambda *_: calls.append('new-target-tests'))
    def fake_run(command, source, **kw):
        if command[:3] == ['npm.cmd','run','build']:
            write(source, 'dist/index.html', '<html/>')
        if command[:2] == ['cargo','build']:
            assert '--locked' in command
            assert tomllib.loads((source/'src-tauri/Cargo.toml').read_text())['package']['version'] == '0.1.2'
            calls.append('release-build')
            write(work, 'cargo-target/release/sample.exe', structured_pe())
    monkeypatch.setattr(generic_exe, 'run', fake_run)
    def verify(path, plan, **kw):
        assert plan['version'] == '0.1.2'
        calls.append('verify-version')
    monkeypatch.setattr('source_postbuild_bridge.verify_setup_version_information', verify)
    monkeypatch.setattr(native_metadata, 'ensure_generated_identity', lambda *a, **kw: calls.append('branding') or {})
    args = SimpleNamespace(name='Sample',version='0.1.2',publisher='Team',recipe=None,window=False,package_format='portable',icon=None,cancel_file=None,build_tools=[],delivery_identity={'name':'Sample','version':'0.1.2','publisher':'Team','source_technology':'Rust + Tauri'},compiled_test_contract_sha256=None,release_config_binding=None,rust_version_transform=transform)
    artifact = generic_exe.planned_build(args, work, root, {})
    assert artifact.suffix == '.zip'
    assert calls == ['new-target-tests','release-build','verify-version','branding','verify-version']


@pytest.mark.parametrize('expert', [True, False])
@pytest.mark.parametrize('portable', [True, False])
def test_shared_build_flow_retargets_and_retests_private_copy(tmp_path, monkeypatch, capsys, expert, portable):
    import os
    import generic_exe
    import native_metadata
    import packaging_contract
    import generic_windows_setup
    from packpilot_core.adapters import planned_builder
    from local_source_prepare import _file_manifest
    from test_recipes import describe
    root = tauri(tmp_path/'original', script='desktop-next/build-windows.ps1')
    # No repository parameter in this fixture; real project can opt in separately.
    write(root, 'desktop-next/build-windows.ps1', 'param([string]$Version, [switch]$SkipInstaller)\n')
    write(root, 'contracts/sample.json', '{}')
    original = snapshot(root)
    original_hash = generic_exe._source_fingerprint(_file_manifest(root)[0])
    out = tmp_path/'out'; out.mkdir()
    class WindowsFacade:
        name = 'nt'
        def __getattr__(self, name): return getattr(os, name)
    monkeypatch.setattr(generic_exe, 'os', WindowsFacade())
    monkeypatch.setattr('shutil.which', lambda name: 'powershell.exe' if name == 'powershell.exe' else None)
    monkeypatch.setattr('project_test_receipts.verified_receipt', lambda source: ({'inputs': {'source_sha256': original_hash}}, '') if expert else (None, 'no receipt'))
    calls = []
    def tests(args, source, env, commands):
        assert source != root
        assert tomllib.loads((source/'desktop-next/src-tauri/Cargo.toml').read_text())['package']['version'] == '0.1.2'
        assert env['CARGO_TARGET_DIR'].endswith('cargo-test-target')
        assert not args._preverified_source_tests
        args.preverified_project_recipe = describe(source, 'generic-project', '')
        calls.append('tests')
    monkeypatch.setattr(planned_builder, '_managed_prebuild_tests', tests)
    def script(command, source, **kw):
        assert command[command.index('-Version')+1] == '0.1.2'
        assert ('-SkipInstaller' in command) is portable
        assert 'CARGO_TARGET_DIR' not in kw['env']
        write(source, 'desktop-next/release/dist/Sample.exe', structured_pe())
        write(source, 'desktop-next/release/dist/assets/runtime.dat', b'runtime')
        if not portable:
            write(source, 'desktop-next/release/Sample-Setup.exe', structured_pe())
        calls.append('script')
    monkeypatch.setattr(generic_exe, 'run_source_windows_recipe', script)
    monkeypatch.setattr('source_postbuild_bridge.verify_setup_version_information', lambda *a, **kw: calls.append('verify-version'))
    monkeypatch.setattr('project_brand_icon.prepare_automatic_icon', lambda source, work: generic_windows_setup.FALLBACK_ICON)
    monkeypatch.setattr(native_metadata, 'ensure_generated_identity', lambda *a, **kw: calls.append('branding') or {'pe_machine_architecture':'x64'})
    monkeypatch.setattr(packaging_contract, 'verify_pe_metadata', lambda exe, meta, **kw: {'version':meta['version'],'publisher':meta['publisher'],'embedded_icon':True,'pe_machine_architecture':'x64'})
    class UnsignedPE:
        def __init__(self, *a, **kw): self.OPTIONAL_HEADER = SimpleNamespace(DATA_DIRECTORY=[SimpleNamespace(Size=0)])
        def close(self): pass
    monkeypatch.setitem(sys.modules, 'pefile', SimpleNamespace(PE=UnsignedPE, DIRECTORY_ENTRY={'IMAGE_DIRECTORY_ENTRY_SECURITY':0}))
    args = SimpleNamespace(source=root, github=None, entry=None, recipe=None, expected_commit=None, component=None,
        test_only=False, inspect_only=False, preflight_build=False, reuse_test_evidence=False, require_test_evidence=expert,
        output=out, managed_jobs=None, use_suite_source_identity=True, source_recipe_jobs=None, name='Sample', icon=None,
        publisher='TestPub', version='0.1.2', project_url='', app_id='', signing_config=None, signing_app=None, license_file=None,
        package_format='portable' if portable else 'setup', delivery_mode='portable_exe' if portable else 'auto', customization_json=None, approved_setup=None, approved_setup_sha256=None,
        window=False, allow_build_tool_downloads=False, authorized=True, use_installed_dependencies=False, cancel_file=None,
        config_file=None, input_response_file=None)
    assert generic_exe._build(args) == 0
    assert calls == (['tests','script','verify-version','branding','verify-version'] if portable else ['tests','script','verify-version','verify-version'])
    assert snapshot(root) == original
    stdout = capsys.readouterr().out
    assert 'PROJECT_TEST_EVIDENCE_INVALIDATED=' in stdout if expert else 'PROJECT_TEST_EVIDENCE_INVALIDATED=' not in stdout
    final = json.loads(next(line.split('=',1)[1] for line in stdout.splitlines() if line.startswith('FINAL_OUTPUT_VERIFIED=')))
    executable, receipt = generic_exe.verified_result_receipt(final)
    assert executable.is_file()
    assert receipt['version'] == '0.1.2' and receipt['tests_passed'] is True
    assert receipt['delivery']['format'] == ('portable' if portable else 'setup')
    assert receipt['rust_version_transform']['original_source_sha256'] == original_hash
    assert receipt['source_sha256'] != original_hash
    assert len(receipt['rust_version_transform']['files']) == 5
