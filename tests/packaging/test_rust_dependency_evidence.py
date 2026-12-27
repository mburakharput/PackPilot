"""Regression coverage for concrete failures found in the r438 review."""
import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from tests.packaging.test_rust_source_context import sample, put
from tests.packaging.test_rust_packaging_adapter import cargo, fake_pe, tauri, write
from rust_windows_adapter import plan, test_inputs as cargo_inputs, stage_payload
from test_recipes import describe


def test_nested_tauri_frontend_gates_and_fingerprints(tmp_path):
    root = tmp_path/'src'; crate = sample(root)
    put(root, 'desktop-next/package.json', json.dumps({'scripts': {'test':'vitest run','typecheck':'tsc --noEmit','build':'tsc && vite build'}}))
    put(root, 'desktop-next/package-lock.json', '{}')
    frontend = put(root, 'desktop-next/src/main.test.ts', 'test("x", () => {})')
    result = describe(root, 'generic-project', '')
    assert result['mode'] == 'cargo-node-tests'
    assert [c[-1] for c in result['commands'][:-1]] == ['ci','test','typecheck','build']
    assert all(c[1:3] == ['--prefix','desktop-next'] for c in result['commands'][:-1])
    assert result['commands'][-1][:2] == ['cargo','test']
    assert frontend.relative_to(root).as_posix() in result['fingerprints']
    old = result['fingerprints']; frontend.write_text('changed')
    assert describe(root,'generic-project','')['fingerprints'] != old
    (root/'desktop-next/package-lock.json').unlink()
    with pytest.raises(ValueError, match='kilit dosyası'):
        describe(root,'generic-project','')


@pytest.mark.parametrize('path', ['../../external','C:/external','../.env','../target/dependency'])
def test_cargo_path_dependency_cannot_escape_root(tmp_path,path):
    root = cargo(tmp_path/'src',extra='[dependencies]\nhelper={path='+json.dumps(path)+'}\n')
    result=plan(root,tmp_path/'out')
    assert result['issues'] and not result['steps']
    with pytest.raises(ValueError,match='Cargo path|Hassas kaynak'):
        cargo_inputs(root)


def test_transitive_local_path_dependency_and_include_evidence(tmp_path):
    root=tmp_path/'src'; crate=sample(root)
    with (crate/'Cargo.toml').open('a') as stream: stream.write('helper={path="../../shared/helper"}\n')
    helper=cargo(root/'shared/helper', name='helper',extra='[target.\'cfg(windows)\'.dependencies]\nleaf={path="../leaf"}\n',library=True)
    leaf=cargo(root/'shared/leaf',name='leaf',library=True)
    shared=put(root,'fixtures/leaf.json','{}')
    put(leaf,'src/lib.rs','const X: &str = include_str!("../../../fixtures/leaf.json");')
    command, inputs = cargo_inputs(root)
    assert {helper/'Cargo.toml',leaf/'src/lib.rs',shared} <= set(inputs)
    assert not plan(root,tmp_path/'out')['issues']
    put(leaf,'src/lib.rs',r'const X: &str = include_str!("..\\..\\..\\..\\outside.json");')
    assert plan(root,tmp_path/'out')['issues']


@pytest.mark.parametrize('value', [r'..\\..\\outside.json', r'\x2e\x2e/../outside.json', r'\u{2e}\u{2e}/../outside.json'])
def test_escaped_include_cannot_hide_outside_path(tmp_path,value):
    from rust_source_context import inspect_includes
    root=tmp_path/'src'; source=put(root,'src/main.rs',f'include_str!("{value}");')
    inputs,issues=inspect_includes(root,[source]); assert not inputs and issues[0][2]=='outside'


def test_multiple_tauri_products_not_frontend_crate_duplicates(tmp_path):
    from source_components import application_component_choices, discover_components, require_leaf_component
    root=tmp_path/'src'
    for name in ('alpha','beta'):
        tauri(root/'apps'/name)
    names={p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
    assert application_component_choices(names,discover_components(names)) == ['apps/alpha','apps/beta']
    require_leaf_component(names,'apps/alpha')
    # A single nested product is not a component-selection problem.
    names={n for n in names if n.startswith('apps/alpha/')}
    assert application_component_choices(names,discover_components(names)) == []


@pytest.mark.parametrize('machine,dll',[(0x9999,False),(0x8664,True)])
def test_pe_wrong_architecture_or_dll_as_exe_is_rejected(tmp_path,machine,dll):
    root=cargo(tmp_path/'src'); work=tmp_path/'work'
    result=plan(root,work)
    write(work,'cargo-target/release/demo.exe',fake_pe(machine,dll=dll))
    with pytest.raises(ValueError): stage_payload(root,work,result)


def test_native_bundler_explicitly_disabled_is_rejected(tmp_path):
    root=tauri(tmp_path/'src'); conf=root/'src-tauri/tauri.conf.json'
    data=json.loads(conf.read_text()); data['bundle']['active']=False; conf.write_text(json.dumps(data))
    put(root,'packpilot-package.json','{"rust":{"artifact":"tauri-nsis"}}')
    result=plan(root,tmp_path/'out'); assert result['issues'] and not result['steps']


def test_required_tools_cover_rustc_and_frontend_node(tmp_path):
    from generic_build_plan import check_plan_tools
    root=tauri(tmp_path/'src'); result=plan(root,tmp_path/'out')
    status=check_plan_tools(result,locator=lambda n: n if n in ('cargo','npm.cmd') else None)
    assert {x['tool'] for x in status['missing']} == {'node','rustc'}


def test_stale_generated_frontend_rejected_before_build(tmp_path,monkeypatch):
    import generic_exe, generic_build_plan, generic_windows_setup
    root=tauri(tmp_path/'src'); work=tmp_path/'out'; work.mkdir()
    put(root,'dist/index.html','stale')
    monkeypatch.setattr(generic_build_plan,'check_plan_tools',lambda _: {'ready':True,'found':[],'missing':[]})
    monkeypatch.setattr(generic_windows_setup,'installer_compiler',lambda _:None)
    monkeypatch.setattr(generic_exe,'run',lambda *a,**k:pytest.fail('stale output must not execute'))
    args=SimpleNamespace(name='Demo',version='1.2.3',publisher='Team',recipe=None,window=False,package_format='portable',icon=None,cancel_file=None,build_tools=[],delivery_identity={},compiled_test_contract_sha256=None,release_config_binding=None)
    with pytest.raises(ValueError,match='taze çıktı'):
        generic_exe.planned_build(args,work,root,{})


def test_git_shape_change_rejects_untracked_or_linked_prefix(tmp_path):
    from github_source_sync import plan as git_plan
    from local_github_pr import _reject_linked_path
    src=tmp_path/'src'; repo=tmp_path/'repo'; repo.mkdir()
    put(src,'engine/main.py','new'); put(repo,'engine','untracked')
    with pytest.raises(ValueError,match='çakışması'):
        git_plan(src,repo,[],reject_link=_reject_linked_path)
    (repo/'engine').unlink(); target=put(tmp_path,'external','secret')
    try: (repo/'engine').symlink_to(target)
    except OSError: pytest.skip('symlink unavailable')
    with pytest.raises(ValueError): git_plan(src,repo,['engine'],reject_link=_reject_linked_path)
