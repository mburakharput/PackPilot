"""Regression for shared contracts/dictionary fixtures in nested Rust crates."""
import json
from pathlib import Path
from zipfile import ZipFile

import pytest

from generic_build_plan import plan_candidate
from generic_exe import preview_project_type
from local_source_prepare import copy_project
from rust_source_context import inspect_includes, literal_includes
from rust_windows_adapter import test_inputs as cargo_inputs, inventory_hints
from source_components import application_component_choices, discover_components
from source_candidates import discover_candidates
from test_recipes import describe
from profile_test_cli import _safe_command_title
from universal_resource_audit import inspect_source


def put(root, name, text):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding='utf-8')
    return p


def sample(root):
    crate = root / 'desktop-next' / 'src-tauri'
    put(crate, 'Cargo.toml', '[package]\nname="desktop-next"\nversion="0.1.0"\n[dependencies]\ntauri="2"\n')
    put(crate, 'Cargo.lock', 'version = 3\n')
    put(crate, 'tauri.conf.json', json.dumps({'productName':'Demo','version':'0.1.0','identifier':'com.example.demo','build':{'frontendDist':'../frontend'}}))
    put(crate, 'src/main.rs', 'fn main() {}')
    put(crate, 'src/archive/providers.rs', 'const CASE: &str = include_str!("../../../contracts/v1/archive_providers.fixture.json");')
    put(crate, 'src/subtitle/turkish_dictionary.rs', 'const WORDS: &str = include_str!("../../../../uygulama/Sozluk/tdk_dogrulanmis_sapka.json");')
    put(root, 'desktop-next/contracts/v1/archive_providers.fixture.json', '{}')
    put(root, 'uygulama/Sozluk/tdk_dogrulanmis_sapka.json', '{}')
    put(root, 'desktop-next/frontend/index.html', '<html>ok</html>')
    return crate


def test_truncated_crate_fails_before_cargo(tmp_path):
    crate = sample(tmp_path / 'original')
    copied = copy_project(crate, tmp_path / 'work' / 'source')
    with pytest.raises(ValueError, match='tam proje kökünü') as err:
        cargo_inputs(copied)
    assert 'archive_providers.fixture.json' in str(err.value)
    assert 'tdk_dogrulanmis_sapka.json' in str(err.value)
    assert not (copied / 'target').exists()
    audit = inspect_source(copied)
    assert {'rust','tauri'} <= set(audit['technologies'])
    assert any('outside' in w for w in audit['warnings'])
    assert not audit['supported_for_release']


def test_full_root_preserves_relative_paths_and_fingerprints(tmp_path):
    root = tmp_path / 'original'
    sample(root)
    copied = copy_project(root, tmp_path / 'work' / 'source')
    recipe = describe(copied, 'generic-project', '')
    assert recipe['commands'] == [['cargo','test','--locked','--manifest-path','desktop-next/src-tauri/Cargo.toml']]
    fixture = 'desktop-next/contracts/v1/archive_providers.fixture.json'
    dictionary = 'uygulama/Sozluk/tdk_dogrulanmis_sapka.json'
    assert {fixture, dictionary} <= set(recipe['fingerprints'])
    put(copied, fixture, '{"changed":true}')
    assert recipe['fingerprints'][fixture] != describe(copied, 'generic-project', '')['fingerprints'][fixture]
    plan = plan_candidate(copied, tmp_path/'out')
    assert not plan['issues'] and plan['selected_recipe']=='desktop-next/src-tauri/Cargo.toml#desktop-next'
    assert plan['rust_frontend']=='desktop-next/frontend'
    assert not plan['release_eligible']


def test_local_zip_and_component_preview_keep_full_root(tmp_path):
    root = tmp_path / 'original'
    sample(root)
    names = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
    assert application_component_choices(names, discover_components(names)) == []
    hints = inventory_hints(names, lambda n:(root/n).read_bytes())
    assert hints['recipe']=='desktop-next/src-tauri/Cargo.toml#desktop-next'
    from source_profile_core import resolve_card_profile
    profile = resolve_card_profile(names, lambda n:(root/n).read_bytes())
    assert profile['_component_root'] == ''
    assert profile['_application_components'] == []
    assert profile['_rust_recipe_choices'] == [hints['recipe']]
    archive=tmp_path/'sample.zip'
    with ZipFile(archive,'w') as z:
        for n in names:
            z.write(root/n, 'wrapped/'+n)
    assert preview_project_type(root)==preview_project_type(archive)=='rust'
    assert discover_candidates(root)['rust_recipes']==discover_candidates(archive)['rust_recipes']==[hints['recipe']]


def test_release_tests_only_on_explicit_selection(tmp_path):
    root = tmp_path / 'original'
    sample(root)
    before = describe(root, 'generic-project', '')
    assert '--release' not in before['commands'][0]
    put(root,'packpilot-package.json',json.dumps({'rust':{'manifest':'desktop-next/src-tauri/Cargo.toml','test_profile':'release'}}))
    after=describe(root,'generic-project','')
    assert after['commands'][0][:4]==['cargo','test','--release','--locked']
    assert 'packpilot-package.json' in after['fingerprints']
    assert 'release' in _safe_command_title(after['commands'][0])
    assert 'debug' in _safe_command_title(before['commands'][0])


def test_literal_scanner_ignores_comments_and_dynamic_expressions(tmp_path):
    code='''// include_str!("../../wrong")
/* nested /* include_bytes!("wrong") */ comment */
const MESSAGE: &str = "include_str!(\\"wrong\\")";
include!(concat!(env!("OUT_DIR"), "/generated.rs"));
include_str!(r#"../fixture.json"#);
include_bytes!("../bytes.bin",);
'''
    assert [value for value,_ in literal_includes(code)]==['../fixture.json','../bytes.bin']


@pytest.mark.parametrize('raw', ['../../outside.json','C:/outside.json','//server/file','../.env'])
def test_unsafe_include_never_reads_outside(tmp_path, raw):
    root=tmp_path/'src'
    source=put(root,'src/main.rs',f'include_str!(r#"{raw}"#);')
    inputs, issues=inspect_includes(root,[source])
    assert not inputs and issues[0][2] in ('outside','unsafe')


def test_conditional_missing_in_root_is_compiler_decision(tmp_path):
    root=tmp_path/'src'
    put(root,'Cargo.toml','[package]\nname="demo"\nversion="0.1.0"')
    put(root,'src/main.rs','#[cfg(unix)] const CASE: &str = include_str!("missing.json");')
    assert cargo_inputs(root)[0]==['cargo','test']


def test_multiple_nested_tauri_requires_manifest(tmp_path):
    root=tmp_path/'source'
    sample(root)
    put(root,'other/Cargo.toml','[package]\nname="other"\nversion="0.1.0"')
    put(root,'other/tauri.conf.json','{}')
    with pytest.raises(ValueError, match='Birden fazla'):
        cargo_inputs(root)
    put(root,'packpilot-package.json',json.dumps({'rust':{'manifest':'desktop-next/src-tauri/Cargo.toml'}}))
    assert cargo_inputs(root)[0][-1]=='desktop-next/src-tauri/Cargo.toml'


def test_rust_char_literals_do_not_swallow_shared_fixture(tmp_path):
    root = tmp_path / 'source'
    source = put(root, 'src/main.rs', '''fn sample<'a>(x: &'a str) {
        let _ = ['"', '\\'', '\\\\', '\\u{1f}'];
        let _ = include_str!("../fixture.json");
    }''')
    fixture = put(root, 'fixture.json', '{}')
    assert inspect_includes(root, [source]) == ({fixture}, [])


def test_nested_tauri_frontend_uses_own_package_and_lock(tmp_path):
    root = tmp_path / 'source'
    crate = sample(root)
    put(crate, 'tauri.conf.json', json.dumps({'build': {'beforeBuildCommand': 'npm run build', 'frontendDist': '../dist'}}))
    put(root, 'desktop-next/package.json', '{"scripts":{"build":"tsc && vite build"}}')
    put(root, 'desktop-next/package-lock.json', '{}')
    put(root, 'package.json', '{"scripts":{"build":"unrelated"}}')
    result = plan_candidate(root, tmp_path / 'out')
    assert not result['issues']
    assert result['steps'][:2] == [['npm.cmd', '--prefix', './desktop-next', 'ci'], ['npm.cmd', '--prefix', './desktop-next', 'run', 'build']]
    assert result['rust_frontend'] == 'desktop-next/dist'
    (root / 'desktop-next/package-lock.json').unlink()
    put(root, 'package-lock.json', '{}')
    assert plan_candidate(root, tmp_path / 'out')['issues']


@pytest.mark.parametrize('transport', ['folder', 'zip', 'github'])
@pytest.mark.parametrize('multiple', [False, True])
def test_application_choices_survive_expert_profile_transport(tmp_path, monkeypatch, transport, multiple):
    """The UI consumes inspect_profile, not the lower-level card resolver."""
    from expert_project_profile import inspect_profile
    from source_profile_core import resolve_card_profile
    root = tmp_path / 'original'
    if multiple:
        put(root, 'pyproject.toml', '[project]\nname="workspace"\n')
        for name in ('one', 'two'):
            put(root, f'apps/{name}/package.json', '{"name":"' + name + '","dependencies":{"electron":"^1"}}')
    else:
        sample(root)
        put(root, 'desktop-next/package.json', '{"name":"desktop-next","scripts":{"build":"vite build"}}')
    names = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
    expected = ['apps/one', 'apps/two'] if multiple else []
    if transport == 'folder':
        profile = inspect_profile(root, include_icon=True)
    elif transport == 'zip':
        archive = tmp_path / 'source.zip'
        with ZipFile(archive, 'w') as z:
            for name in names:
                z.write(root / name, 'wrapped/' + name)
        profile = inspect_profile(archive, include_icon=True)
    else:
        import github_repository_preview
        preview = resolve_card_profile(names, lambda n: (root / n).read_bytes())
        preview['commit_sha'] = 'a' * 40
        monkeypatch.setattr(github_repository_preview, 'preview_repository', lambda *a, **kw: preview)
        profile = inspect_profile('owner/repo', mode='github', include_icon=True)
    assert profile['_application_components'] == expected
    assert len(profile['_source_components']) == (3 if multiple else 2)
    if not multiple:
        assert profile['recipe'] == 'desktop-next/src-tauri/Cargo.toml#desktop-next'
        assert profile['_rust_recipe_choices'] == [profile['recipe']]
        assert not profile.get('_component_root')
