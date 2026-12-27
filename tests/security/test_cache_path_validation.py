"""Regression coverage for verified r441 engineering audit defects."""
from pathlib import Path
from hashlib import sha256
import json
import pytest
from packpilot_core.errors import CacheError, RecoveryError, ValidationError
from packpilot_core.services.build_cache import SmartBuildCache
from packpilot_core.services.execution_engine import UnifiedExecutionEngine, reconcile_interrupted_remote_release
from packpilot_core.services.dependency_graph import analyze_project_graph
from local_source_prepare import _file_manifest


def digest(data):
    return sha256(data).hexdigest()


@pytest.mark.parametrize('operation', ['clear', 'get', 'quota'])
def test_cache_index_cannot_delete_outside_file(tmp_path, operation):
    cache = SmartBuildCache(tmp_path / 'cache', max_bytes=5)
    outside = tmp_path / 'must-survive.txt'
    outside.write_bytes(b'original')
    key = 'a' * 64
    record = dict(key=key, ecosystem='cargo', path=str(outside), artifact_sha256='b'*64,
                  size_bytes=100, verified=True, last_used_at='old')
    cache.index_path.write_text(json.dumps({'schema': 1, 'entries': {key: record}}))
    if operation == 'clear':
        cache.clear()
    elif operation == 'get':
        assert cache.get_verified_artifact(key) is None
    else:
        src = tmp_path / 'artifact'
        src.write_bytes(b'12345')
        cache.put_verified_artifact(key='c'*64, ecosystem='cargo', artifact_path=src)
    assert outside.read_bytes() == b'original'


def test_cache_rejects_path_traversal_and_full_key_collision(tmp_path):
    cache = SmartBuildCache(tmp_path / 'cache')
    src = tmp_path / 'artifact'
    src.write_bytes(b'first')
    for key, eco in [('../evil', 'cargo'), ('a'*64, '../evil')]:
        with pytest.raises(CacheError):
            cache.put_verified_artifact(key=key, ecosystem=eco, artifact_path=src)
    one = 'a'*64
    two = 'a'*16+'b'*48
    cache.put_verified_artifact(key=one, ecosystem='cargo', artifact_path=src)
    src.write_bytes(b'second')
    cache.put_verified_artifact(key=two, ecosystem='cargo', artifact_path=src)
    assert cache.get_verified_artifact(one).read_bytes() == b'first'
    assert cache.get_verified_artifact(two).read_bytes() == b'second'


def test_cache_rejects_parent_symlink(tmp_path):
    cache = SmartBuildCache(tmp_path / 'cache')
    outside = tmp_path / 'outside'
    outside.mkdir()
    target = outside / 'artifact'
    target.write_bytes(b'original')
    key = 'a'*64
    directory = cache.root / 'objects-v2' / 'cargo'
    directory.mkdir(parents=True)
    (directory / key).symlink_to(outside, target_is_directory=True)
    fake = dict(key=key, ecosystem='cargo', path=str(directory/key/'artifact'), verified=True,
                artifact_sha256=digest(b'original'), size_bytes=8)
    cache.index_path.write_text(json.dumps({'schema': 1, 'entries': {key:fake}}))
    assert cache.get_verified_artifact(key) is None
    assert target.read_bytes() == b'original'
    cache.index_path.write_text(json.dumps({'schema': 1, 'entries': {key:fake}}))
    cache.clear()
    assert target.read_bytes() == b'original'


def test_engine_requires_order_content_and_not_paused(tmp_path):
    engine = UnifiedExecutionEngine(None)
    proof = tmp_path / 'proof.json'
    proof.write_bytes(b'proof')
    kwargs = dict(evidence_path=proof, evidence_sha256=digest(b'proof'))
    with pytest.raises(RecoveryError):
        engine.record_stage('expert-source', 'skipped')
    with pytest.raises(RecoveryError):
        engine.record_stage('expert-release', 'completed', **kwargs)
    with pytest.raises(RecoveryError):
        engine.record_stage('expert-source', 'completed', evidence_sha256='a'*64)
    with pytest.raises(RecoveryError):
        engine.record_stage('expert-source', 'completed', evidence_path=proof, evidence_sha256='a'*64)
    engine.pause()
    assert not engine.can_run_stage('expert-source')[0]
    with pytest.raises(RecoveryError):
        engine.record_stage('expert-source', 'completed', **kwargs)
    engine.resume()
    engine.record_stage('expert-source', 'completed', **kwargs)
    assert engine.can_run_stage('expert-config')[0]
    proof.write_bytes(b'changed')
    assert engine.progress_percent() == 0
    assert not engine.can_run_stage('expert-config')[0]
    engine.cancel()
    with pytest.raises(RecoveryError):
        engine.record_stage('expert-source', 'running')
    assert UnifiedExecutionEngine(None).progress_percent() == 0


@pytest.mark.parametrize('asset', [{'name':'a.exe'}, {'name':'a.exe','sha256':'invalid'}, {'name':'a.exe','digest':'sha256:'+'b'*64}])
def test_missing_or_wrong_remote_digest_never_verified(asset):
    result = reconcile_interrupted_remote_release(expected_tag='v1', expected_assets={'a.exe':'a'*64},
                    remote_releases=[{'tag_name':'v1','draft':True,'assets':[asset]}])
    assert result['action'] != 'reuse_verified_draft'
    assert result['mismatched_assets'] == ['a.exe']


def test_remote_native_digest_and_duplicate_names():
    asset = {'name':'a.exe','digest':'sha256:'+'a'*64}
    rel = {'tag_name':'v1','draft':True,'assets':[asset]}
    assert reconcile_interrupted_remote_release(expected_tag='v1',expected_assets={'a.exe':'a'*64},remote_releases=[rel])['action']=='reuse_verified_draft'
    rel['assets'].append(asset)
    with pytest.raises(ValidationError):
        reconcile_interrupted_remote_release(expected_tag='v1',expected_assets={'a.exe':'a'*64},remote_releases=[rel])


def test_nested_tauri_and_shared_literal_resource(tmp_path):
    frontend = tmp_path / 'desktop-next'
    backend = frontend / 'src-tauri'
    (backend / 'src').mkdir(parents=True)
    (frontend / 'package.json').write_text('{}')
    (backend / 'Cargo.toml').write_text('[package]\nname="demo"\n')
    (backend / 'tauri.conf.json').write_text('{"productName":"Demo"}')
    (tmp_path / 'contracts').mkdir()
    (tmp_path / 'contracts' / 'fixture.json').write_text('{}')
    (backend / 'src' / 'main.rs').write_text('const X: &str = include_str!("../../../contracts/fixture.json");')
    graph = analyze_project_graph(tmp_path)
    assert graph.delivery_units == ('Demo',)
    assert {(n.role,n.relative_path) for n in graph.nodes} >= {('frontend','desktop-next'),('backend','desktop-next/src-tauri'),('shared-resource','contracts/fixture.json')}


def test_parallel_manifest_deterministic(tmp_path):
    for i in reversed(range(70)):
        (tmp_path / f'{i:03d}.txt').write_text(str(i))
    files, _ = _file_manifest(tmp_path)
    assert list(files) == sorted(files)
