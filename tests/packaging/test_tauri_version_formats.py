"""Actual shared Rust retarget and plan paths; no compiler or Windows acceptance."""
import json
import shutil
from pathlib import Path

import pytest

from rust_release_version import prepare
from rust_windows_adapter import (_load_tauri_config, _read_tauri_file, declared_version,
                                  inventory_hints, plan, test_inputs as rust_test_inputs)
from tests.packaging.test_rust_dynamic_release_version import tauri, write, snapshot


@pytest.mark.parametrize('kind', ['json5', 'toml'])
@pytest.mark.parametrize('portable', [True, False])
def test_retarget_actual_plan_for_alternative_formats(tmp_path, kind, portable):
    original = tauri(tmp_path / 'original')
    app = original / 'desktop-next'
    (app / 'src-tauri/tauri.conf.json').unlink()
    if kind == 'json5':
        name, overlay = 'tauri.conf.json5', 'tauri.windows.conf.json5'
        base = """{productName:'Sample', version:'0.1.0', identifier:'com.example.sample',
          build:{beforeBuildCommand:'npm run build',frontendDist:'../dist',},
          plugins:{example:{message:'comma,} // not comment',version:'keep-me'}},} // comment"""
        patch = "{version:'0.1.1', plugins:{example:{extra:'http://example.invalid'}},}"
    else:
        name, overlay = 'Tauri.toml', 'Tauri.windows.toml'
        base = '''productName = "Sample"\nversion = "0.1.0" # keep\nidentifier = "com.example.sample"\n[build]\nbeforeBuildCommand = "npm run build"\nfrontendDist = "../dist"\n[plugins.example]\nversion = "keep-me"\nmessage = "comma,} // not comment"\n'''
        patch = 'version = "0.1.1"\n[plugins.example]\nextra = "http://example.invalid"\n'
    write(app, 'src-tauri/' + name, base)
    write(app, 'src-tauri/' + overlay, patch)
    before = snapshot(original)
    private = tmp_path / 'work' / 'source'
    shutil.copytree(original, private)
    cfg = private / 'desktop-next/src-tauri' / name
    expected = _load_tauri_config(cfg)
    expected['version'] = '0.1.2'
    assert declared_version(private) == '0.1.1'
    initial_paths = snapshot(private)
    assert inventory_hints(initial_paths, initial_paths.__getitem__)['version'] == '0.1.1'
    proof = prepare(private, '0.1.2')
    assert _load_tauri_config(cfg) == expected
    assert _read_tauri_file(cfg)['version'] == '0.1.2'
    assert _read_tauri_file(cfg.with_name(overlay))['version'] == '0.1.2'
    assert cfg.relative_to(private).as_posix() in proof['files']
    assert cfg.with_name(overlay).relative_to(private).as_posix() in proof['files']
    assert set([cfg, cfg.with_name(overlay)]) <= set(rust_test_inputs(private)[1])
    candidate = plan(private, tmp_path / 'output', portable_only=portable)
    assert not candidate['issues'], candidate['issues']
    assert candidate['rust_tauri'] is True
    assert declared_version(private) == '0.1.2'
    assert not prepare(private, '0.1.2')['files']
    assert snapshot(original) == before
    paths = snapshot(private)
    hints = inventory_hints(paths, paths.__getitem__)
    assert hints['technology'] == 'Rust + Tauri'
    assert hints['version'] == '0.1.2'


@pytest.mark.parametrize('reference', ['../package.json', 'version.json'])
def test_external_version_reference_preserved_and_fingerprinted(tmp_path, reference):
    root = tauri(tmp_path/'source')
    cfg = root/'desktop-next/src-tauri/tauri.conf.json'
    data = json.loads(cfg.read_text())
    data['version'] = reference
    cfg.write_text(json.dumps(data))
    version_path = cfg.parent.parent/'package.json' if reference.startswith('..') else write(cfg.parent, reference, '{"version":"0.1.0"}')
    assert declared_version(root) == '0.1.0'
    proof = prepare(root, '0.1.2')
    assert json.loads(cfg.read_text())['version'] == reference
    assert json.loads(version_path.read_text())['version'] == '0.1.2'
    assert version_path.relative_to(root).as_posix() in proof['files']
    assert version_path in rust_test_inputs(root)[1]
    assert declared_version(root) == '0.1.2'
    current = snapshot(root)
    assert inventory_hints(current, current.__getitem__)['version'] == '0.1.2'
    assert json.loads((cfg.parent.parent/'package-lock.json').read_text())['packages']['']['version'] == '0.1.2'


@pytest.mark.parametrize('invalid', ['../../unrelated.json', 'https://example.invalid/version.json', 'other/package.json', 'wrong.json'])
def test_unowned_or_ambiguous_references_fail_before_writing(tmp_path, invalid):
    root = tauri(tmp_path/'source')
    cfg = root/'desktop-next/src-tauri/tauri.conf.json'
    write(root, 'unrelated.json', '{"version":"0.1.0"}')
    write(cfg.parent, 'other/package.json', '{"name":"other", "version":"0.1.0"}')
    write(cfg.parent, 'wrong.json', '{"version":"bad"}')
    data = json.loads(cfg.read_text()); data['version'] = invalid
    cfg.write_text(json.dumps(data))
    before = snapshot(root)
    with pytest.raises(ValueError):
        prepare(root, '0.1.2')
    assert snapshot(root) == before


@pytest.mark.parametrize('data', ["{version:'0.1.0',version:'0.1.1'}", '{version:NaN}', '{version:1e999}', '{version:Infinity}'])
def test_malformed_json5_rejected_before_edit(tmp_path, data):
    root = tauri(tmp_path/'source')
    cfg = root/'desktop-next/src-tauri/tauri.conf.json'
    cfg.unlink()
    write(cfg.parent,'tauri.conf.json5',data)
    before = snapshot(root)
    with pytest.raises(ValueError):
        prepare(root,'0.1.2')
    assert snapshot(root) == before


def test_windows_merge_patch_deletes_and_replaces_arrays(tmp_path):
    root = tauri(tmp_path/'source')
    cfg = root/'desktop-next/src-tauri/tauri.conf.json'
    data = json.loads(cfg.read_text()); data['plugins'] = {'one': {'a': 1, 'b': [1,2]}}
    cfg.write_text(json.dumps(data))
    write(cfg.parent, 'tauri.windows.conf.json', '{"version":null,"plugins":{"one":{"a":null,"b":[3]}}}')
    assert _load_tauri_config(cfg)['plugins'] == {'one': {'b': [3]}}
    assert 'version' not in _load_tauri_config(cfg)
    prepare(root,'0.1.2')
    assert 'version' not in _load_tauri_config(cfg)
    assert declared_version(root) == '0.1.2'


def test_multiple_windows_overrides_rejected(tmp_path):
    root = tauri(tmp_path/'source')
    cfg = root/'desktop-next/src-tauri/tauri.conf.json'
    write(cfg.parent,'tauri.windows.conf.json','{"version":"0.1.0"}')
    write(cfg.parent,'tauri.windows.conf.json5',"{version:'0.1.0'}")
    before = snapshot(root)
    with pytest.raises(ValueError):
        prepare(root,'0.1.2')
    assert snapshot(root) == before


def test_already_matching_cargo_does_not_leave_stale_frontend(tmp_path):
    root = tauri(tmp_path/'source')
    prepare(root,'0.1.2')
    app = root/'desktop-next'
    package = app/'package.json'
    data = json.loads(package.read_text()); data['version']='0.1.0';package.write_text(json.dumps(data))
    proof = prepare(root,'0.1.2')
    assert set(proof['files']) == {'desktop-next/package.json'}
    assert json.loads(package.read_text())['version'] == '0.1.2'


def test_linked_state_and_evidence_cannot_be_trusted(hardlink_pair, tmp_path):
    import os, hashlib
    from packpilot_core.storage import read_json_safe, atomic_write_json, locked_json_update
    from packpilot_core.services.execution_engine import UnifiedExecutionEngine
    from packpilot_core.errors import RecoveryError
    original = tmp_path/'original.json'; original.write_text('{"safe":true}')
    alias = tmp_path/'alias.json'; hardlink_pair(original, alias)
    with pytest.raises(ValueError):
        read_json_safe(alias)
    with pytest.raises(ValueError):
        atomic_write_json(alias, {'safe':False})
    with pytest.raises(ValueError):
        locked_json_update(alias, lambda x: {'safe':False})
    with pytest.raises(RecoveryError):
        UnifiedExecutionEngine(None).record_stage('expert-source','completed', evidence_path=alias,
                                                  evidence_sha256=hashlib.sha256(alias.read_bytes()).hexdigest())
    assert original.read_text() == '{"safe":true}'


def test_duplicate_or_directory_state_never_defaults_to_empty(tmp_path):
    from packpilot_core.storage import read_json_safe, locked_json_update
    state = tmp_path/'state.json'; state.write_text('{"key":1,"key":2}')
    with pytest.raises(ValueError):
        locked_json_update(state, lambda x: {'key':3})
    assert state.read_text() == '{"key":1,"key":2}'
    directory = tmp_path/'folder'; directory.mkdir()
    with pytest.raises(ValueError):
        read_json_safe(directory, default={})


def test_external_state_change_during_update_is_not_overwritten(tmp_path):
    from packpilot_core.storage import locked_json_update
    state = tmp_path/'state.json'; state.write_text('{"value":1}')
    def concurrent(data):
        state.write_text('{"value":200}')
        return {'value':3}
    with pytest.raises(ValueError, match='güncelleme sırasında değişti'):
        locked_json_update(state, concurrent)
    assert state.read_text() == '{"value":200}'


def test_mutation_during_evidence_read_is_rejected(tmp_path):
    from packpilot_core.storage import open_stable_regular
    path = tmp_path/'proof'; path.write_bytes(b'original')
    with pytest.raises(ValueError, match='okunurken değişti'):
        with open_stable_regular(path) as stream:
            assert stream.read() == b'original'
            path.write_bytes(b'different')


@pytest.mark.parametrize('bundle', [{'active':False}, {'windows':{'webviewInstallMode':{'type':'fixedRuntime','path':'../outside'}}}])
def test_native_bundle_windows_override_cannot_bypass_existing_guards(tmp_path, bundle):
    from tests.packaging.test_rust_extended_adapters import project
    root = project(tmp_path,'tauri-nsis')
    write(root,'src-tauri/tauri.windows.conf.json',json.dumps({'bundle':bundle}))
    candidate = plan(root,tmp_path/'output')
    assert candidate['issues'] and not candidate['steps']
