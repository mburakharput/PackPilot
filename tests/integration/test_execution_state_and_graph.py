"""Shared workflow evidence, static graph and capability regression tests."""
from types import SimpleNamespace
import pytest
from automatic_workflow_state import matching_test_evidence, can_reuse_verified_test
from core_workflow_evidence import TestState as Outcome, bound_test_state
from source_evidence_contract import evidence_contract
from source_dependency_map import dependency_map, dependency_map_text
from technology_capability import static_capabilities

CTX = ('app', 'github', 'owner/repo')
COMMIT = 'a' * 40


@pytest.mark.parametrize('value', [False, True, 0.0, '0', None, 1, 130, [], {'passed': True}])
def test_auto_only_accepts_exact_exit_code(value):
    pending = {'context': CTX, 'reuse_test': True}
    assert not matching_test_evidence(pending, CTX, COMMIT, (CTX, COMMIT, value))
    assert not can_reuse_verified_test(pending, CTX, COMMIT, (CTX, COMMIT, value))


def test_shared_test_state_distinguishes_deferred_and_cancelled():
    pending = {'context': CTX, 'reuse_test': True}
    assert matching_test_evidence(pending, CTX, COMMIT, (CTX, COMMIT, 0))
    assert matching_test_evidence(pending, CTX, COMMIT, (CTX, COMMIT, 'compiled-test-required'))
    assert not can_reuse_verified_test(pending, CTX, COMMIT, (CTX, COMMIT, 'compiled-test-required'))
    assert bound_test_state((CTX, COMMIT, 130), CTX, COMMIT) is Outcome.CANCELLED
    assert bound_test_state((CTX, COMMIT), CTX, COMMIT) is Outcome.MISSING
    assert bound_test_state((CTX, COMMIT, 0), CTX, 'different') is Outcome.MISSING
    assert bound_test_state((CTX, COMMIT, SimpleNamespace(passed=True)), CTX, COMMIT, legacy=True) is Outcome.PASSED
    assert bound_test_state((CTX, COMMIT, SimpleNamespace(passed='yes')), CTX, COMMIT, legacy=True) is Outcome.FAILED


def _contract():
    return evidence_contract({'execution_authorized': False, 'technology': 'Rust',
        'component_root': 'desktop', 'capabilities': {'groups': {
            'dependencies': [
                {'field': 'rust_dependencies', 'source': 'desktop/src-tauri/Cargo.toml', 'value': 'tauri@2'},
                {'field': 'dependencies', 'source': 'desktop/package.json', 'value': 'react@19'},
                {'field': 'dependencies', 'source': 'outside/package.json', 'value': 'other'},
                {'field': 'dependencies', 'source': 'desktop/package.json', 'value': 'private@git+https://example.invalid'},
            ], 'structure': [
                {'field': 'local_dependency_declared', 'source': 'desktop/src-tauri/Cargo.toml', 'value': 'shared'}
            ]}}}, component='desktop')


def test_graph_scopes_distinguishes_declarations_and_is_not_authority():
    contract = _contract()
    graph = dependency_map(contract)
    assert graph['source_token'] == contract['source_token']
    assert graph['manifests'] == ['desktop/package.json', 'desktop/src-tauri/Cargo.toml']
    assert len(graph['edges']) == 3
    assert not any(edge['resolved'] for edge in graph['edges'])
    assert graph['execution_authorized'] is graph['publish_authorized'] is False
    assert 'other' not in dependency_map_text(contract)
    assert 'https://' not in dependency_map_text(contract)
    assert 'shared' in dependency_map_text(contract)
    assert 'çözümlenmedi' in dependency_map_text(contract)
    graph['edges'].clear()
    assert len(dependency_map(contract)['edges']) == 3


def test_graph_refuses_malformed_and_sensitive_sources():
    c = _contract()
    c['groups']['dependencies'] = tuple({'field': 'package', 'source': p, 'value': 'x'} for p in
                                        ('../Cargo.toml', '/a/package.json', 'C:/foo', 'desktop/.env', 'desktop/secret/x'))
    assert len(dependency_map(c)['edges']) == 1
    c['publish_authorized'] = True
    assert dependency_map(c) is None
    assert dependency_map(None) is None


def test_graph_marks_upstream_limit():
    c = _contract()
    c['groups']['dependencies'] = tuple({'field': 'package', 'source': 'desktop/package.json', 'value': str(i)} for i in range(120))
    assert dependency_map(c)['potentially_truncated']
    assert 'sınırlıdır' in dependency_map_text(c)


def test_capabilities_never_promote_static_plan_to_verified_build():
    technology = {'primary': 'rust', 'evidence': ['Cargo.toml'], 'issues': [], 'build_verified': True}
    candidate = {'technology': 'rust', 'candidate_only': True, 'steps': [['cargo', 'build']], 'output_kind': 'exe', 'release_eligible': True}
    recipe = {'mode': 'cargo-tests', 'commands': [['cargo', 'test']]}
    result = static_capabilities(technology, candidate, recipe)
    assert [r['state'] for r in result['levels']] == ['observed','observed','planned','planned', 'unverified','unverified','unverified','unverified']
    assert result['publish_authorized'] is result['execution_authorized'] is False
    for blocked in ({**candidate, 'selection_required': True}, {**candidate, 'issues': ['missing']}, {**candidate, 'technology': 'node'}):
        assert static_capabilities(technology, blocked, recipe)['levels'][3]['state'] == 'unresolved'
    assert static_capabilities(None, None)['levels'][0]['state'] == 'unresolved'


def test_reuse_requires_nonempty_local_fingerprint_and_real_commit():
    ctx = ('app', 'computer', '/src')
    pending = {'context': ctx, 'reuse_test': True}
    assert not can_reuse_verified_test(pending, ctx, '', (ctx, '', 0),
        local_fingerprint_now='', local_fingerprint_verified=(ctx, ''))
    assert not can_reuse_verified_test({'context': CTX, 'reuse_test': True}, CTX, 'bad', (CTX, 'bad', 0))


def test_plan_rejects_symlink_source_root(tmp_path):
    from generic_build_plan import plan_candidate
    source = tmp_path / 'real'; source.mkdir()
    (source / 'Cargo.toml').write_text('[package]\nname="a"\nversion="0.1.0"\n')
    alias = tmp_path / 'alias'; alias.symlink_to(source, target_is_directory=True)
    with pytest.raises(ValueError):
        plan_candidate(alias, tmp_path / 'output')


def _cache_spec(tmp_path):
    import os
    root = tmp_path / ('b' * 24)
    return {'root': root, 'python': root / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python'),
            'marker': root / 'packpilot-ready.json', 'key': root.name, 'inputs': {'req':'hash'},
            'base_python': 'fixture', 'python_version': (3, 12, 0), 'dependencies': []}


def test_cache_marker_checks_inputs_and_interpreter_content(tmp_path):
    from project_test_environment import prepare
    import json
    from pathlib import Path
    spec = _cache_spec(tmp_path)
    calls = []
    def runner(argv, **kwargs):
        calls.append(argv)
        assert '--copies' in argv
        spec['python'].parent.mkdir(parents=True)
        spec['python'].write_bytes(b'fixture-executable')
        return SimpleNamespace(returncode=0)
    logs = []
    assert prepare(spec, run=runner, emit=logs.append) == str(spec['python'])
    assert prepare(spec, run=runner, emit=logs.append) == str(spec['python'])
    assert len(calls) == 1
    spec['python'].write_bytes(b'corrupted')
    prepare(spec, run=runner, emit=logs.append)
    assert len(calls) == 2 and spec['python'].read_bytes() == b'fixture-executable'
    marker = json.loads(spec['marker'].read_text()); marker['inputs'] = {'different': 'hash'}
    spec['marker'].write_text(json.dumps(marker))
    prepare(spec, run=runner, emit=logs.append)
    assert len(calls) == 3
    assert any('"status": "reused"' in line for line in logs)


def test_cache_symlink_is_rejected_before_execution(tmp_path):
    from project_test_environment import prepare
    spec = _cache_spec(tmp_path)
    external = tmp_path / 'external'; external.mkdir()
    (external / 'keep').write_text('safe')
    spec['root'].symlink_to(external, target_is_directory=True)
    with pytest.raises(ValueError):
        prepare(spec, run=lambda *a, **kw: pytest.fail('must not execute'), emit=lambda _:None)
    assert (external / 'keep').read_text() == 'safe'
