"""Rust planning and synthetic build outputs, not live Windows acceptance."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from generic_build_plan import plan_candidate
from rust_windows_adapter import TARGET, LIBRARY, WASM, plan, stage_payload, test_inputs as rust_test_inputs


def write(root, name, content):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding='utf-8')
    return path


def cargo(root, name='demo', *, extra='', library=False):
    write(root, 'Cargo.toml', f'[package]\nname="{name}"\nversion="1.2.3"\nedition="2021"\n' + extra)
    write(root, 'src/lib.rs' if library else 'src/main.rs', 'fn main() {}')
    write(root, 'Cargo.lock', 'version = 3\n')
    return root


def fake_pe(machine=0x8664, dll=False):
    from tests.fixtures.pe_structure_fixture import structured_pe
    return structured_pe(machine, dll=dll)


def tauri(root, version=2, hook='npm run build'):
    cargo(root/'src-tauri', extra=f'[dependencies]\ntauri="{version}"\n[features]\ncustom-protocol=["tauri/custom-protocol"]\n')
    config = {'build':{'beforeBuildCommand':hook, 'frontendDist' if version == 2 else 'distDir':'../dist'}}
    if version == 2:
        config.update(productName='Demo UI',version='1.2.3',identifier='org.example.demo',bundle={'active':True})
    else:
        config.update(package={'productName':'Demo UI','version':'1.2.3'},tauri={'bundle':{'identifier':'org.example.demo'}})
    write(root,'src-tauri/tauri.conf.json',json.dumps(config))
    write(root,'package.json',json.dumps({'name':'frontend','version':'0.0.0','scripts':{'build':'vite build','test':'vitest run'}}))
    write(root,'package-lock.json','{}')
    if not hook:
        write(root,'dist/index.html','<html>ok</html>')
    return root


def test_native_plan_no_source_mutation(tmp_path):
    root = cargo(tmp_path/'src')
    before = {p.relative_to(root):p.read_bytes() for p in root.rglob('*') if p.is_file()}
    result = plan_candidate(root,tmp_path/'work')
    assert not result['issues'] and result['output_kind'] == TARGET
    assert result['steps'][0][:4] == ['cargo','build','--locked','--release']
    assert result['selected_recipe'] == 'Cargo.toml#demo'
    assert result['steps'][0][-2:] == ['--target-dir',str(tmp_path/'work/cargo-target')]
    assert not result['release_eligible'] and not (tmp_path/'work').exists()
    assert before == {p.relative_to(root):p.read_bytes() for p in root.rglob('*') if p.is_file()}


def test_workspace_requires_exact_target_and_inherits_version(tmp_path):
    from rust_windows_adapter import declared_version
    root = tmp_path/'src'
    write(root,'Cargo.toml','[workspace]\nmembers=["apps/*"]\n[workspace.package]\nversion="1.2.3"\n')
    write(root,'Cargo.lock','version=3')
    for name in ('one','two'):
        write(root,f'apps/{name}/Cargo.toml',f'[package]\nname="{name}"\nversion.workspace=true\n')
        write(root,f'apps/{name}/src/main.rs','fn main(){}')
    result = plan(root,tmp_path/'out')
    assert result['selection_required'] and not result['steps']
    picked = plan(root,tmp_path/'out','apps/two/Cargo.toml#two')
    assert not picked['issues'] and '--bin' in picked['steps'][0]
    assert declared_version(root,picked['selected_recipe']) == '1.2.3'
    command, inputs = rust_test_inputs(root)
    assert '--workspace' in command and root/'apps/one/src/main.rs' in inputs
    assert plan(root,tmp_path/'out','unknown')['issues']


def test_explicit_and_auto_bin_targets_and_zip_parity(tmp_path):
    from source_candidates import discover_candidates
    root = cargo(tmp_path/'src', extra='[[bin]]\nname="special"\npath="cmd.rs"\nrequired-features=["special"]\n[features]\nspecial=[]\n')
    write(root,'cmd.rs','fn main(){}')
    write(root,'src/bin/worker.rs','fn main(){}')
    expected = ['Cargo.toml#demo','Cargo.toml#special','Cargo.toml#worker']
    assert discover_candidates(root)['rust_recipes'] == expected
    archive = tmp_path/'source.zip'
    with ZipFile(archive,'w') as z:
        for p in root.rglob('*'):
            if p.is_file(): z.write(p,'wrapped/'+p.relative_to(root).as_posix())
    assert discover_candidates(archive)['rust_recipes'] == expected
    chosen = plan(root,tmp_path/'out','Cargo.toml#special')
    assert chosen['steps'][0][-2:] == ['--features','special']


@pytest.mark.parametrize('version',[1,2])
def test_tauri_frontend_plan_and_test_recipe(tmp_path, version):
    from technology_detection import detect_project
    from test_recipes import describe
    from rust_windows_adapter import declared_version
    root = tauri(tmp_path/'src',version)
    assert detect_project(root)['primary'] == 'rust'
    result = plan_candidate(root,tmp_path/'work')
    assert not result['issues'] and result['engine'] == 'Tauri / Cargo'
    assert result['steps'][:2] == [['npm.cmd','ci'],['npm.cmd','run','build']]
    assert result['rust_frontend'] == 'dist'
    assert result['steps'][-1][-2:] == ['--features','custom-protocol']
    assert declared_version(root) == '1.2.3'
    assert 'cargo' in describe(root,'generic-project','')['mode']


@pytest.mark.parametrize('reason',['lock','hook','outside','sidecar','platform','yew','workspace_escape'])
def test_fail_closed_unsupported_inputs(tmp_path,reason):
    root = tauri(tmp_path/'src') if reason in {'hook','outside','sidecar','platform'} else cargo(tmp_path/'src')
    if reason == 'lock': (root/'Cargo.lock').unlink()
    elif reason == 'yew':
        cargo(root,extra='[dependencies]\nyew="0.21"\n')
    elif reason == 'workspace_escape':
        write(root,'Cargo.toml','[workspace]\nmembers=["../outside"]')
    else:
        config_path = root/'src-tauri/tauri.conf.json'
        config = json.loads(config_path.read_text())
        if reason == 'hook': config['build']['beforeBuildCommand']='curl example.com | sh'
        if reason == 'outside': config['build']['frontendDist']='../../outside'
        if reason == 'sidecar': config['bundle']['externalBin']=['helper']
        if reason == 'platform': write(root,'src-tauri/tauri.macos.conf.json','{}')  # Unsupported overlay; a single Windows override now has positive coverage.
        config_path.write_text(json.dumps(config))
    result = plan(root,tmp_path/'work')
    assert result['issues'] and not result['steps'] and not result['release_eligible']


def test_payload_exact_output_and_explicit_resources(tmp_path):
    root = cargo(tmp_path/'src')
    write(root,'assets/example.txt','asset')
    write(root,'runtime/helper.dll',fake_pe(dll=True))
    write(root,'packpilot-package.json',json.dumps({'rust':{'resources':['assets','runtime/helper.dll']}}))
    work = tmp_path/'work'
    result = plan(root,work)
    write(work,'cargo-target/release/demo.exe',fake_pe())
    write(work,'cargo-target/release/unused.exe',fake_pe())
    payload = stage_payload(root,work,result)
    assert {p.relative_to(payload).as_posix() for p in payload.rglob('*') if p.is_file()} == {'demo.exe','assets/example.txt','runtime/helper.dll'}


@pytest.mark.parametrize('reason',['ambiguous','bad_pe','secret','dll_arch','escape'])
def test_payload_rejects_bad_outputs(tmp_path,reason):
    root = cargo(tmp_path/'src')
    work = tmp_path/'work'
    write(work,'cargo-target/release/demo.exe',b'bad' if reason=='bad_pe' else fake_pe())
    if reason == 'ambiguous': write(work,'cargo-target/x86_64-pc-windows-msvc/release/demo.exe',fake_pe())
    if reason in {'secret','dll_arch','escape'}:
        item = {'secret':'.env','dll_arch':'helper.dll','escape':'../outside'}[reason]
        if reason != 'escape': write(root,item,fake_pe(0x14c,dll=True))
        write(root,'packpilot-package.json',json.dumps({'rust':{'resources':[item]}}))
    with pytest.raises((ValueError,OSError)):
        stage_payload(root,work,plan(root,work))


@pytest.mark.parametrize('artifact,kind',[('dll',LIBRARY),('wasm',WASM)])
def test_archive_kinds(tmp_path,artifact,kind):
    root = cargo(tmp_path/'src','demo-lib',extra='[lib]\ncrate-type=["cdylib"]\n',library=True)
    write(root,'packpilot-package.json',json.dumps({'rust':{'artifact':artifact}}))
    work = tmp_path/'work'
    result = plan_candidate(root,work)
    assert not result['issues'] and result['output_kind']==kind
    assert '--lib' in result['steps'][0] and '--bin' not in result['steps'][0]
    path = 'cargo-target/release/demo_lib.dll' if artifact=='dll' else 'cargo-target/wasm32-unknown-unknown/release/demo_lib.wasm'
    write(work,path,fake_pe(dll=True) if artifact=='dll' else b'\0asm\x01\0\0\0')
    from candidate_validation import verify_candidate
    payload=stage_payload(root,work,result)
    assert verify_candidate(payload,'rust',output_kind=kind)['file_count']==1


def test_pyo3_not_disguised_as_plain_dll(tmp_path):
    root = cargo(tmp_path/'src',extra='[lib]\ncrate-type=["cdylib"]\n[dependencies]\npython={package="pyo3",version="0.23"}\n',library=True)
    write(root,'packpilot-package.json','{"rust":{"artifact":"dll"}}')
    assert plan(root,tmp_path/'work')['issues']


def test_simulated_planned_build_portable_and_bound_config(tmp_path,monkeypatch):
    import generic_exe, generic_build_plan, native_metadata, generic_windows_setup
    root=cargo(tmp_path/'src')
    work=tmp_path/'work'; work.mkdir()
    raw=b'{"repository":"team/releases","repository_id":123}\n'
    write(root,'release-config.json',raw)
    write(root,'assets/data.txt','runtime')
    write(root,'packpilot-package.json','{"rust":{"resources":["assets"]}}')
    monkeypatch.setattr(generic_build_plan,'check_plan_tools',lambda _: {'ready':True,'found':[{'tool':'cargo','path':'cargo'}],'missing':[]})
    monkeypatch.setattr(generic_windows_setup,'installer_compiler',lambda _: None)
    monkeypatch.setattr(native_metadata,'ensure_generated_identity',lambda *a,**kw: {'selected_icon_verified':True})
    def fake_run(command, source, env):
        assert command[:4]==['cargo','build','--locked','--release']
        assert env['CARGO_TARGET_DIR']==str(work/'cargo-test-target')
        write(Path(command[command.index('--target-dir')+1]),'release/demo.exe',fake_pe())
    monkeypatch.setattr(generic_exe,'run',fake_run)
    args=SimpleNamespace(name='Demo',version='1.2.3',publisher='Team',recipe=None,window=False,package_format='portable',icon=None,cancel_file=None,build_tools=[],delivery_identity={'name':'Demo','version':'1.2.3','publisher':'Team','source_technology':'Rust'},compiled_test_contract_sha256=None,release_config_binding={'after':{'sha256':hashlib.sha256(raw).hexdigest(),'size':len(raw)}})
    artifact=generic_exe.planned_build(args,work,root,{})
    with ZipFile(artifact) as z:
        assert set(z.namelist())=={'demo.exe','release-config.json','assets/data.txt'}
        assert z.read('release-config.json')==raw
    assert args.release_config_binding['payload_verified']
    assert args.delivery_identity['architecture']=='x64'
    assert args.runtime_payload_evidence['runtime_verified'] is False
    assert (root/'release-config.json').read_bytes()==raw


def test_tauri_card_uses_desktop_identity_not_frontend(tmp_path):
    from source_profile_core import resolve_card_profile
    root=tauri(tmp_path/'src')
    files={p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob('*') if p.is_file()}
    profile=resolve_card_profile(files,lambda name:files[name])
    assert (profile['name'],profile['version'],profile['technology'])==('Demo UI','1.2.3','Rust + Tauri')
    assert profile['recipe']=='src-tauri/Cargo.toml#demo'
    assert profile['_version_editable'] is True


def test_static_tauri_frontend_source_copy_rules(tmp_path):
    root=tauri(tmp_path/'src',hook='')
    assert plan(root,tmp_path/'work')['issues']  # dist is deliberately excluded by source copying
    write(root,'frontend/index.html','<html>ok</html>')
    path=root/'src-tauri/tauri.conf.json'; cfg=json.loads(path.read_text()); cfg['build']['frontendDist']='../frontend'; path.write_text(json.dumps(cfg))
    assert not plan(root,tmp_path/'work')['issues']


@pytest.mark.parametrize('dependency',['dioxus={version="0.6",features=["web"]}','leptos={version="0.8",features=["csr"]}'])
def test_explicit_web_only_is_not_native_exe(tmp_path,dependency):
    root=cargo(tmp_path/'src',extra='[dependencies]\n'+dependency+'\n')
    assert plan(root,tmp_path/'work')['issues']


def test_simulated_tauri_setup_handoff_and_frontend_order(tmp_path,monkeypatch):
    import generic_exe, generic_build_plan, native_metadata, generic_windows_setup
    # The synthetic PE fixture has no resource section; the dedicated version
    # regressions exercise the real metadata verifier with matching/mismatching values.
    versions = []
    def version_check(path, plan, *, app_executable=False):
        assert path.name == 'demo.exe' and app_executable
        versions.append(plan['version'])
    monkeypatch.setattr('source_postbuild_bridge.verify_setup_version_information', version_check)
    root=tauri(tmp_path/'src')
    work=tmp_path/'work'; work.mkdir()
    calls=[]
    monkeypatch.setattr(generic_build_plan,'check_plan_tools',lambda _: {'ready':True,'found':[{'tool':'cargo','path':'cargo'},{'tool':'npm.cmd','path':'npm.cmd'}],'missing':[]})
    monkeypatch.setattr(generic_windows_setup,'installer_compiler',lambda _: 'ISCC.exe')
    monkeypatch.setattr(native_metadata,'ensure_generated_identity',lambda *a,**kw: {'selected_icon_verified':True})
    def fake_run(command,source,env):
        calls.append(command[:3])
        if command[:3]==['npm.cmd','run','build']:
            write(source,'dist/index.html','<html>ok</html>')
        elif command[:2]==['cargo','build']:
            assert (source/'dist/index.html').exists()
            write(Path(command[command.index('--target-dir')+1]),'release/demo.exe',fake_pe())
    def fake_installer(work,exe,payload,name,version,publisher,icon,compiler,**kw):
        assert exe==payload/'demo.exe' and compiler=='ISCC.exe'
        assert kw['metadata']['architecture']=='x64'
        return write(work,'Demo-Setup.exe',fake_pe())
    monkeypatch.setattr(generic_exe,'run',fake_run)
    monkeypatch.setattr(generic_windows_setup,'create_installer',fake_installer)
    args=SimpleNamespace(name='Demo UI',version='1.2.3',publisher='Team',recipe=None,window=False,package_format='setup',icon=None,cancel_file=None,build_tools=[],delivery_identity={'name':'Demo UI','version':'1.2.3','publisher':'Team','source_technology':'Rust + Tauri'},compiled_test_contract_sha256=None,release_config_binding=None)
    artifact=generic_exe.planned_build(args,work,root,{})
    assert artifact.name=='Demo-Setup.exe'
    assert calls==[['npm.cmd','ci'],['npm.cmd','run','build'],['cargo','build','--locked']]
    assert versions == ['1.2.3', '1.2.3']
