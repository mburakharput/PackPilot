"""Extended Rust candidate recipes: no live Rust/Windows compiler required."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from tests.packaging.test_rust_packaging_adapter import write, cargo, fake_pe, tauri
from generic_build_plan import plan_candidate, check_plan_tools
from rust_windows_adapter import plan, stage_payload, inventory_hints, declared_version
from rust_special_adapter import WEB, WHEEL, NODE, BUNDLE, SERVER
from candidate_validation import verify_candidate


def setting(root, artifact, **kw):
    write(root, 'packpilot-package.json', json.dumps({'rust': {'artifact': artifact, **kw}}))


def project(tmp_path, mode):
    root = tmp_path / 'src'
    if mode.startswith('tauri-'):
        tauri(root)
        setting(root, mode)
    elif mode == 'trunk':
        cargo(root, extra='[dependencies]\nyew="0.21"\n')
        write(root, 'index.html', '<html/>')
        write(root, 'Trunk.toml', '[build]\ntarget="index.html"\n')
    elif mode == 'maturin':
        cargo(root, library=True, extra='[lib]\ncrate-type=["cdylib"]\n[dependencies]\npyo3="0.24"\n')
        write(root, 'pyproject.toml', '[build-system]\nrequires=["maturin"]\nbuild-backend="maturin"\n[project]\nname="demo"\nversion="1.2.3"\n')
    elif mode in ('napi','neon'):
        cargo(root, library=True, extra=f'[lib]\ncrate-type=["cdylib"]\n[dependencies]\n{mode}="1"\n')
        write(root, 'package.json', json.dumps({'name':'demo','version':'1.2.3','devDependencies':{'@napi-rs/cli':'3.0.0'} if mode=='napi' else {}}))
        write(root, 'package-lock.json', '{}')
    elif mode == 'dioxus-web':
        cargo(root, extra='[dependencies]\ndioxus={version="0.7",features=["web"]}\n')
        write(root, 'Dioxus.toml', '[application]\nname="demo"\n')
    elif mode == 'leptos-ssr':
        cargo(root, extra='[package.metadata.leptos]\nsite-root="target/site"\nbin-cargo-args=["--locked"]\nlib-cargo-args=["--locked"]\n')
    return root


@pytest.mark.parametrize('mode,kind,command', [('trunk',WEB,'trunk'),('maturin',WHEEL,'maturin'),('napi',NODE,'npx.cmd'),('neon',NODE,'cargo'),('tauri-nsis',BUNDLE,'cargo'),('tauri-msi',BUNDLE,'cargo'),('dioxus-web',WEB,'dx'),('leptos-ssr',SERVER,'cargo')])
def test_plan_and_inventory(mode,kind,command,tmp_path):
    root=project(tmp_path,mode); work=tmp_path/'work'
    result=plan_candidate(root,work)
    assert not result['issues'], result['issues']
    assert result['output_kind']==kind and result['steps'][-1][0]==command
    assert result['rust_special']['mode']==mode and not result['release_eligible']
    assert not work.exists() and declared_version(root,result['selected_recipe'])=='1.2.3'
    files={p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob('*') if p.is_file()}
    assert inventory_hints(files,files.__getitem__)['recipe']==result['selected_recipe']
    assert plan(root,work,'wrong')['issues']
    assert check_plan_tools(result,locator=lambda name: 'C:/tool/'+name)['ready']


def fake_wheel(output):
    output.mkdir(parents=True,exist_ok=True)
    with ZipFile(output/'demo-1.2.3-cp312-cp312-win_amd64.whl','w') as z:
        z.writestr('demo.pyd',fake_pe(dll=True))
        for n in ('METADATA','WHEEL','RECORD'):
            z.writestr('demo-1.2.3.dist-info/'+n,'fixture')


def build_output(work,mode):
    out=work/'rust-special-output'
    if mode=='trunk':
        write(out,'index.html','<html/>'); write(out,'app.js','//js'); write(out,'app.wasm',b'\0asm\1\0\0\0')
    elif mode=='dioxus-web':
        out=work/'cargo-target/dx/demo/release/web/public'
        write(out,'index.html','<html/>'); write(out,'app.js','//js'); write(out,'app.wasm',b'\0asm\1\0\0\0')
    elif mode=='leptos-ssr':
        write(work,'cargo-target/release/demo.exe',fake_pe()); write(work,'cargo-target/site/pkg/app.wasm',b'\0asm\1\0\0\0'); write(work,'cargo-target/site/pkg/app.js','//js')
    elif mode=='maturin': fake_wheel(out)
    elif mode=='napi':
        write(out,'demo.win32-x64-msvc.node',fake_pe(dll=True)); write(out,'index.js','//js')
    elif mode=='neon': write(work,'cargo-target/release/demo.dll',fake_pe(dll=True))
    elif mode=='tauri-nsis':
        write(work,'cargo-target/release/demo.exe',fake_pe())
        write(work,'cargo-target/release/bundle/nsis/demo-setup.exe',fake_pe())
    elif mode=='tauri-msi':
        write(work,'cargo-target/release/demo.exe',fake_pe())
        write(work,'cargo-target/release/bundle/msi/demo.msi',bytes.fromhex('d0cf11e0a1b11ae1')+b'fixture')


@pytest.mark.parametrize('mode',['trunk','maturin','napi','neon','tauri-nsis','tauri-msi','dioxus-web','leptos-ssr'])
def test_managed_worker_archive(mode,tmp_path,monkeypatch):
    import generic_exe, generic_build_plan
    version_checks = []
    def verify_version(path, plan, *, app_executable=False):
        assert plan['version'] == '1.2.3'
        version_checks.append((path.name, app_executable))
    monkeypatch.setattr('source_postbuild_bridge.verify_setup_version_information', verify_version)
    root=project(tmp_path,mode); work=tmp_path/'work'; work.mkdir()
    result=plan_candidate(root,work)
    calls=[]
    monkeypatch.setattr(generic_build_plan,'check_plan_tools',lambda _: {'ready':True,'found':[],'missing':[]})
    def run(command,source,env):
        calls.append(command)
        if command[1:2]!=['ci']:
            assert env['CARGO_TARGET_DIR']==str(work/'cargo-target')
        if mode.startswith('tauri-') and command[:3]==['npm.cmd','run','build']:
            write(source,'dist/index.html','<html/>')
        if len(calls)==len(result['steps']): build_output(work,mode)
    monkeypatch.setattr(generic_exe,'run',run)
    args=SimpleNamespace(name='Demo',version='1.2.3',publisher='Team',recipe=result['selected_recipe'],window=False,package_format='auto',icon=None,cancel_file=None,build_tools=[],delivery_identity={'name':'Demo','source_technology':'Rust'},compiled_test_contract_sha256=None,release_config_binding=None)
    artifact=generic_exe.planned_build(args,work,root,{})
    assert artifact.suffix=='.zip' and args.runtime_payload_evidence['runtime_verified'] is False
    with ZipFile(artifact) as z:
        assert z.testzip() is None and z.namelist()
    assert len(calls)==len(result['steps'])
    if mode=='napi': assert calls[-1][:3]==['npx.cmd','--no-install','napi']
    if mode.startswith('tauri-'):
        assert ('demo.exe', True) in version_checks
        if mode == 'tauri-nsis':
            assert ('demo-setup.exe', False) in version_checks


@pytest.mark.parametrize('mode,reason',[('trunk','hook'),('maturin','version'),('napi','lock'),('tauri-nsis','webview'),('dioxus-web','fullstack'),('leptos-ssr','lockargs')])
def test_bad_source_stops_before_execution(mode,reason,tmp_path):
    root=project(tmp_path,mode)
    if reason=='hook': write(root,'Trunk.toml','[[hooks]]\ncommand="bad"\n')
    elif reason=='version': write(root,'pyproject.toml','[build-system]\nbuild-backend="maturin"\n[project]\nversion="2.0.0"\n')
    elif reason=='lock': (root/'package-lock.json').unlink()
    elif reason=='webview':
        p=root/'src-tauri/tauri.conf.json'; data=json.loads(p.read_text()); data['bundle']['windows']={'webviewInstallMode':{'type':'fixedRuntime','path':'../outside'}}; p.write_text(json.dumps(data))
    elif reason=='fullstack':
        setting(root,'dioxus-web'); p=root/'Cargo.toml'; p.write_text(p.read_text().replace('"web"','"web","fullstack"'))
    elif reason=='lockargs':
        p=root/'Cargo.toml'; p.write_text(p.read_text().replace('lib-cargo-args=["--locked"]','lib-cargo-args=[]'))
    result=plan_candidate(root,tmp_path/'work')
    assert result['issues'] and not result['steps']


def test_bad_web_and_wheel_and_node_output(tmp_path):
    web=tmp_path/'web'; write(web,'index.html','html'); write(web,'app.js','js'); write(web,'app.wasm',b'bad')
    with pytest.raises(ValueError): verify_candidate(web,'rust',output_kind=WEB)
    node=tmp_path/'node'; write(node,'a.node',fake_pe());
    with pytest.raises(ValueError): verify_candidate(node,'rust',output_kind=NODE)
    wheel=tmp_path/'wheel'; wheel.mkdir()
    with ZipFile(wheel/'bad.whl','w') as z: z.writestr('../escape','bad')
    with pytest.raises(ValueError): verify_candidate(wheel,'rust',output_kind=WHEEL)


@pytest.mark.parametrize('reason',['ok','missing','ambiguous','architecture'])
def test_runtime_closure(reason,tmp_path,monkeypatch):
    import rust_runtime_dependencies as runtime
    root=cargo(tmp_path/'src'); setting(root,'exe',runtime_dirs=['redistributables'])
    write(root,'redistributables/helper.dll',fake_pe(0x14c if reason=='architecture' else 0x8664,dll=True))
    if reason!='missing': write(root,'redistributables/leaf.dll',fake_pe(dll=True))
    if reason=='ambiguous': write(root,'redistributables/other/helper.dll',fake_pe(dll=True))
    monkeypatch.setattr(runtime,'imports',lambda p: {'helper.dll','KERNEL32.dll'} if p.name=='demo.exe' else {'leaf.dll'} if p.name=='helper.dll' else set())
    work=tmp_path/'work'; write(work,'cargo-target/release/demo.exe',fake_pe())
    result=plan(root,work)
    if reason=='ok': assert {p.name for p in stage_payload(root,work,result).iterdir()}=={'demo.exe','helper.dll','leaf.dll'}
    else:
        with pytest.raises(ValueError): stage_payload(root,work,result)


def electron(tmp_path,kind='exe'):
    root=cargo(tmp_path/'src',library=kind=='node',extra='[lib]\ncrate-type=["cdylib"]\n[dependencies]\nnapi="3"\n' if kind=='node' else '')
    setting(root,'electron',electron_kind=kind)
    write(root,'main.js','// Electron')
    write(root,'package.json',json.dumps({'name':'demo','version':'1.2.3','main':'main.js','scripts':{'build':'electron-builder'},'devDependencies':{'electron':'35','electron-builder':'26'},'build':{'extraResources':[{'from':'build/packpilot-rust','to':'rust-native'}]}}))
    write(root,'package-lock.json','{}')
    return root


@pytest.mark.parametrize('kind',['exe','node'])
def test_hybrid_plan_stage_and_packaged_proof(tmp_path,kind):
    from rust_electron_adapter import stage, verify_packaged
    root=electron(tmp_path,kind); work=tmp_path/'work'
    result=plan_candidate(root,work)
    assert not result['issues'],result['issues']
    assert result['engine']=='Rust + Electron / electron-builder'
    assert result['steps'][1][:4]==['cargo','build','--locked','--release']
    detail=result['rust_electron']
    write(work,'cargo-target/release/'+detail['native'],fake_pe(dll=kind=='node'))
    native=stage(root,work,detail)
    write(root,'dist/win-unpacked/demo.exe',fake_pe()); write(root,'dist/win-unpacked/resources/app.asar','asar')
    write(root,'dist/win-unpacked/resources/rust-native/'+native.name,native.read_bytes())
    assert verify_packaged(root,native)['native_sha256']==hashlib.sha256(native.read_bytes()).hexdigest()
    write(root,'dist/win-unpacked/resources/rust-native/'+native.name,b'changed')
    with pytest.raises(ValueError): verify_packaged(root,native)


def test_hybrid_missing_mapping_is_blocked(tmp_path):
    root=electron(tmp_path); p=root/'package.json'; data=json.loads(p.read_text()); data['build']['extraResources']=[]; p.write_text(json.dumps(data))
    result=plan_candidate(root,tmp_path/'work')
    assert result['issues'] and not result['steps']


@pytest.mark.parametrize('mode',['trunk','maturin','napi','neon','tauri-nsis','dioxus-web','leptos-ssr'])
def test_zip_preview_matches_local(mode,tmp_path):
    from source_candidates import discover_candidates
    from generic_exe import preview_project_type
    root=project(tmp_path,mode)
    archive=tmp_path/'source.zip'
    with ZipFile(archive,'w') as z:
        for p in root.rglob('*'):
            if p.is_file(): z.write(p,'wrapped/'+p.relative_to(root).as_posix())
    assert preview_project_type(root)==preview_project_type(archive)=='rust'
    assert discover_candidates(root)['rust_recipes']==discover_candidates(archive)['rust_recipes']
    assert discover_candidates(root)['rust_recipes']


def test_hybrid_worker_uses_common_setup_and_rejects_unverified_native(tmp_path,monkeypatch):
    import generic_exe, generic_build_plan, generic_windows_setup, electron_windows_adapter
    work=tmp_path/'work'; work.mkdir(); root=electron(work)
    monkeypatch.setattr(generic_build_plan,'check_plan_tools',lambda _: {'ready':True,'found':[],'missing':[]})
    monkeypatch.setattr(generic_windows_setup,'installer_compiler',lambda _: 'ISCC.exe')
    calls=[]
    def run(command,source,env):
        calls.append(command)
        if command[:2]==['cargo','build']:
            assert env['CARGO_TARGET_DIR']==str(work/'cargo-test-target')
            write(work,'cargo-target/release/demo.exe',fake_pe())
        if command[0]=='npx.cmd':
            assert '--publish' in command and 'never' in command
            native=source/'build/packpilot-rust/demo.exe'
            write(source,'dist/win-unpacked/demo.exe',fake_pe())
            write(source,'dist/win-unpacked/resources/app.asar','asar')
            write(source,'dist/win-unpacked/resources/rust-native/demo.exe',native.read_bytes())
    monkeypatch.setattr(generic_exe,'run',run)
    monkeypatch.setattr(electron_windows_adapter,'standard_setup',lambda *a,**kw: write(work,'Demo-Setup.exe',fake_pe()))
    args=SimpleNamespace(name='Demo',version='1.2.3',publisher='Team',recipe=None,window=False,package_format='setup',icon=None,cancel_file=None,build_tools=[],delivery_identity={'name':'Demo'},compiled_test_contract_sha256=None,release_config_binding=None)
    assert generic_exe.planned_build(args,work,root,{}).name=='Demo-Setup.exe'
    assert [c[0] for c in calls]==['npm.cmd','cargo','npx.cmd']
    with pytest.raises(ValueError,match='taze'):
        generic_exe.planned_build(args,work,root,{})
