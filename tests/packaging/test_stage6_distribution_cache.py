import time

import pytest

from packpilot_core.errors import CacheError
from packpilot_core.services import build_distribution_cache as bdc
from packpilot_core.services.build_distribution_cache import (
    DistributionCache, compute_distribution_key, production_cache_allowed)

H = 'a' * 64


def context(**over):
    base = dict(ecosystem='cargo', original_source_sha256=H, source_transform_sha256='b' * 64, target_version='0.1.2',
                lockfile_sha256=H, compiler_version='rustc 1.80', toolchain_versions={'cargo': '1.80'},
                architecture='x64', target_triple='x86_64-pc-windows-msvc', profile='release', features=['a'],
                framework_version='2', build_script_sha256='c' * 64, build_parameters=['--locked'],
                package_settings={}, safe_env={}, release_config={'repo_id': 1}, adapter='rust', adapter_version='1')
    base.update(over)
    return base


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setattr(bdc, 'VERIFIED_PRODUCTION_RECIPES', frozenset({('rust', '1')}))


def dist(root):
    (root / 'sub').mkdir(parents=True)
    (root / 'app.exe').write_bytes(b'MZ' + b'1' * 50)
    (root / 'sub' / 'runtime.dll').write_bytes(b'dll')
    (root / 'sidecar.exe').write_bytes(b'side')
    return root


@pytest.mark.parametrize('field,value', [
    ('original_source_sha256', 'd' * 64), ('source_transform_sha256', 'd' * 64), ('target_version', '0.1.3'),
    ('lockfile_sha256', 'd' * 64), ('compiler_version', 'x'), ('toolchain_versions', {'cargo': '2'}),
    ('architecture', 'arm64'), ('target_triple', 'aarch64-pc-windows-msvc'), ('profile', 'debug'),
    ('features', ['b']), ('framework_version', '3'), ('build_script_sha256', 'd' * 64),
    ('build_parameters', []), ('package_settings', {'x': 1}), ('release_config', {'repo_id': 2}),
    ('adapter_version', '2')])
def test_every_context_field_changes_the_key(field, value):
    assert compute_distribution_key(context()) != compute_distribution_key(context(**{field: value}))


def test_incomplete_or_unsafe_context_is_rejected():
    bad = context()
    del bad['target_triple']
    with pytest.raises(CacheError):
        compute_distribution_key(bad)
    with pytest.raises(CacheError):
        compute_distribution_key(context(safe_env={'GITHUB_TOKEN': 'x'}))


def test_production_is_off_until_recipe_is_verified(tmp_path):
    assert not production_cache_allowed('rust', '1')
    cache = DistributionCache(tmp_path / 'c')
    with pytest.raises(CacheError, match='doğrulanmış değil'):
        cache.put(compute_distribution_key(context()), dist(tmp_path / 'd'), verified=True, adapter='rust', adapter_version='1')


def test_hit_requires_complete_distribution(tmp_path, enabled):
    cache = DistributionCache(tmp_path / 'c')
    key = compute_distribution_key(context())
    cache.put(key, dist(tmp_path / 'd'), verified=True, adapter='rust', adapter_version='1')
    payload = cache.get(key)
    assert payload is not None and (payload / 'sub' / 'runtime.dll').read_bytes() == b'dll'


@pytest.mark.parametrize('damage', ['modify', 'missing', 'extra'])
def test_tampered_distribution_is_rejected_and_dropped(tmp_path, enabled, damage):
    cache = DistributionCache(tmp_path / 'c')
    key = compute_distribution_key(context())
    cache.put(key, dist(tmp_path / 'd'), verified=True, adapter='rust', adapter_version='1')
    payload = cache.base / key / 'payload'
    if damage == 'modify':
        (payload / 'sub' / 'runtime.dll').write_bytes(b'evil')
    elif damage == 'missing':
        (payload / 'sidecar.exe').unlink()
    else:
        (payload / 'extra.dll').write_bytes(b'x')
    assert cache.get(key) is None
    assert not (cache.base / key).exists()


def test_unverified_and_empty_distributions_are_refused(tmp_path, enabled):
    cache = DistributionCache(tmp_path / 'c')
    key = compute_distribution_key(context())
    with pytest.raises(CacheError):
        cache.put(key, dist(tmp_path / 'd'), verified=False, adapter='rust', adapter_version='1')
    (tmp_path / 'empty').mkdir()
    with pytest.raises(CacheError):
        cache.put(key, tmp_path / 'empty', verified=True, adapter='rust', adapter_version='1')


def test_hard_link_in_distribution_is_refused(hardlink_pair, tmp_path, enabled):
    import os
    source = dist(tmp_path / 'd')
    hardlink_pair(source / 'app.exe', tmp_path / 'outside.exe')
    with pytest.raises(CacheError):
        DistributionCache(tmp_path / 'c').put(compute_distribution_key(context()), source, verified=True, adapter='rust', adapter_version='1')


def test_quota_evicts_only_cache_entries(tmp_path, enabled):
    cache = DistributionCache(tmp_path / 'c', max_bytes=120)
    outside = tmp_path / 'keep.txt'
    outside.write_text('keep')
    keys = []
    for i in range(3):
        key = compute_distribution_key(context(target_version=f'0.1.{i}'))
        keys.append(key)
        cache.put(key, dist(tmp_path / f'd{i}'), verified=True, adapter='rust', adapter_version='1')
    assert cache.total_bytes() <= 120
    assert cache.get(keys[-1]) is not None
    assert outside.read_text() == 'keep'
    assert cache.clear() >= 1 and outside.exists()


def test_warm_hit_is_measurably_cheaper_than_cold_copy(tmp_path, enabled):
    source = tmp_path / 'big'
    source.mkdir()
    for i in range(40):
        (source / f'f{i}.bin').write_bytes(bytes([i]) * 200_000)
    cache = DistributionCache(tmp_path / 'c')
    key = compute_distribution_key(context())
    cold = time.perf_counter()
    cache.put(key, source, verified=True, adapter='rust', adapter_version='1')
    cold = time.perf_counter() - cold
    warm = time.perf_counter()
    assert cache.get(key) is not None
    warm = time.perf_counter() - warm
    print(f'PERF cold={cold:.4f}s warm={warm:.4f}s')
    assert warm < cold


def test_concurrent_put_and_get_stay_consistent(tmp_path, enabled):
    import threading
    cache = DistributionCache(tmp_path / 'c')
    key = compute_distribution_key(context())
    dist(tmp_path / 'd')
    errors = []

    def work(i):
        try:
            for _ in range(3):
                try:
                    cache.put(key, tmp_path / 'd', verified=True, adapter='rust', adapter_version='1')
                except CacheError:
                    pass
                payload = cache.get(key)
                assert payload is None or (payload / 'app.exe').exists()
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=work, args=(i,)) for i in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert not errors
    assert cache.get(key) is not None


def test_dependency_and_output_caches_use_separate_roots(tmp_path, enabled):
    from packpilot_core.services.build_cache import SmartBuildCache, SUPPORTED_ECOSYSTEMS
    assert {'python', 'cargo', 'npm', 'pnpm', 'yarn', 'bun', 'electron', 'nuget', 'cmake', 'ninja', 'maven', 'gradle', 'go', 'flutter'} <= SUPPORTED_ECOSYSTEMS
    dep = SmartBuildCache(tmp_path / 'dep')
    out = DistributionCache(tmp_path / 'out')
    out.put(compute_distribution_key(context()), dist(tmp_path / 'd'), verified=True, adapter='rust', adapter_version='1')
    assert dep.clear() == 0 and out.get(compute_distribution_key(context())) is not None
