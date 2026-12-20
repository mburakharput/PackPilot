from types import SimpleNamespace as NS
import os

import pytest

from packpilot_core.errors import CacheError
from packpilot_core.services import build_distribution_cache as bdc
from packpilot_core.services.build_distribution_cache import DistributionCache, compute_distribution_key
from packpilot_core.services.build_cache_context import build_distribution_context, lockfile_fingerprint
from packpilot_core.services import sdk_requirements as sdk

H = 'a' * 64


def _dist(root):
    root.mkdir()
    (root / 'app.exe').write_bytes(b'MZ' + b'X' * 64)
    (root / 'runtime.dll').write_bytes(b'dll-runtime')
    return root


def test_distribution_cache_stages_verified_copy_with_entrypoint(tmp_path, monkeypatch):
    monkeypatch.setattr(bdc, 'VERIFIED_PRODUCTION_RECIPES', frozenset({('rust-native-script', '1')}))
    context = {
        'ecosystem': 'cargo', 'original_source_sha256': H, 'source_transform_sha256': 'b' * 64,
        'target_version': '0.1.2', 'lockfile_sha256': H, 'compiler_version': 'rustc=1.80.0',
        'toolchain_versions': {'rustc': '1.80.0'}, 'architecture': 'x64',
        'target_triple': 'x86_64-pc-windows-msvc', 'profile': 'release', 'features': [],
        'framework_version': '2', 'build_script_sha256': 'c' * 64, 'build_parameters': [],
        'package_settings': {}, 'safe_env': {}, 'release_config': {},
        'adapter': 'rust-native-script', 'adapter_version': '1',
    }
    key = compute_distribution_key(context)
    source = _dist(tmp_path / 'payload')
    cache = DistributionCache(tmp_path / 'cache')
    cache.put(key, source, verified=True, adapter='rust-native-script', adapter_version='1',
              entrypoint='app.exe')
    work = tmp_path / 'work'
    work.mkdir()
    staged = cache.stage(key, work / 'payload-copy')
    assert staged['entrypoint'] == 'app.exe'
    assert (staged['path'] / 'app.exe').read_bytes() == (source / 'app.exe').read_bytes()
    assert (staged['path'] / 'runtime.dll').read_bytes() == b'dll-runtime'
    assert source.exists(), 'Cache staging must never move or mutate the original build output.'


def test_distribution_cache_rejects_entrypoint_outside_inventory(tmp_path, monkeypatch):
    monkeypatch.setattr(bdc, 'VERIFIED_PRODUCTION_RECIPES', frozenset({('rust-native-script', '1')}))
    context = {
        'ecosystem': 'cargo', 'original_source_sha256': H, 'source_transform_sha256': 'b' * 64,
        'target_version': '1.0.0', 'lockfile_sha256': '', 'compiler_version': 'unknown',
        'toolchain_versions': {}, 'architecture': 'x64', 'target_triple': 'native',
        'profile': 'release', 'features': [], 'framework_version': '', 'build_script_sha256': 'c' * 64,
        'build_parameters': [], 'package_settings': {}, 'safe_env': {}, 'release_config': {},
        'adapter': 'rust-native-script', 'adapter_version': '1',
    }
    with pytest.raises(CacheError):
        DistributionCache(tmp_path / 'cache').put(compute_distribution_key(context), _dist(tmp_path / 'dist'),
            verified=True, adapter='rust-native-script', adapter_version='1', entrypoint='../outside.exe')


def test_build_cache_context_binds_lockfiles_script_toolchain_and_release(tmp_path):
    (tmp_path / 'Cargo.toml').write_text('[package]\nname="demo"\nversion="0.1.0"\n')
    (tmp_path / 'Cargo.lock').write_text('version = 3\n')
    (tmp_path / 'build-windows.ps1').write_text('param([string]$Version)\n')
    args = NS(target_architecture='x64', architecture=None, delivery_identity={'app_id': 'app-id'},
              package_format='portable', delivery_mode='portable_exe', name='Demo', publisher='Publisher',
              package_customization={}, recipe='release', entry='', features=['desktop'],
              build_profile='release', framework_version='2.0.0')
    sdk_result = {'selected': {'cargo': {'path': '/sdk/cargo.exe', 'version': '1.80.0'},
                               'rustc': {'path': '/sdk/rustc.exe', 'version': '1.80.0'}}}
    recipe = {'script': tmp_path / 'build-windows.ps1', 'rust_native': True, 'recipe': 'app#demo'}
    first, adapter, version = build_distribution_context(
        tmp_path, original_source_sha256=H, source_transform_sha256='b' * 64,
        target_version='0.1.2', technology='rust', args=args, environment={'CARGO_BUILD_TARGET': 'x86_64-pc-windows-msvc', 'RUSTFLAGS': '-C opt-level=3', 'GITHUB_TOKEN': 'not-included'},
        sdk_resolution=sdk_result, recipe=recipe,
        release_binding={'repository_id': 42, 'repository': 'owner/repo', 'token': 'never-include'})
    key1 = compute_distribution_key(first)
    assert adapter == 'rust-native-script' and version == '1'
    assert first['toolchain_versions'] == {'cargo': '1.80.0', 'rustc': '1.80.0'}
    assert first['safe_env'] == {'CARGO_BUILD_TARGET': 'x86_64-pc-windows-msvc', 'RUSTFLAGS': '-C opt-level=3'}
    assert 'token' not in str(first).casefold() and 'GITHUB_TOKEN' not in str(first)
    (tmp_path / 'Cargo.lock').write_text('version = 4\n')
    second, _, _ = build_distribution_context(
        tmp_path, original_source_sha256=H, source_transform_sha256='b' * 64,
        target_version='0.1.2', technology='rust', args=args, environment={'CARGO_BUILD_TARGET': 'x86_64-pc-windows-msvc'},
        sdk_resolution=sdk_result, recipe=recipe,
        release_binding={'repository_id': 42, 'repository': 'owner/repo'})
    assert compute_distribution_key(second) != key1


def test_lockfile_fingerprint_rejects_symlinked_lockfile(tmp_path):
    (tmp_path / 'Cargo.lock').write_text('version=3')
    external = tmp_path.parent / 'outside.lock'
    external.write_text('secret')
    try:
        (tmp_path / 'nested').mkdir()
        (tmp_path / 'nested' / 'package-lock.json').symlink_to(external)
    except OSError:
        pytest.skip('Symlink creation is unavailable on this host.')
    with pytest.raises((ValueError, OSError)):
        lockfile_fingerprint(tmp_path)


def test_detect_requirements_covers_maven_gradle_flutter_cmake_and_meson(tmp_path):
    (tmp_path / 'pom.xml').write_text('<project><properties><maven.compiler.release>17</maven.compiler.release></properties></project>')
    (tmp_path / 'build.gradle.kts').write_text('java { toolchain { languageVersion = JavaLanguageVersion.of(21) } }')
    (tmp_path / 'pubspec.yaml').write_text('name: demo\nenvironment:\n  sdk: ">=3.4.0 <4.0.0"\n  flutter: ">=3.22.0"\n')
    (tmp_path / 'CMakeLists.txt').write_text('cmake_minimum_required(VERSION 3.26)\n')
    (tmp_path / 'meson.build').write_text("project('demo', 'c', meson_version: '>=1.3.0')\n")
    result = sdk.detect_requirements(tmp_path)
    assert result['javac']['minimum'] == '21'
    assert result['dart']['minimum'] == '3.4.0'
    assert result['flutter']['minimum'] == '3.22.0'
    assert result['cmake']['minimum'] == '3.26'
    assert result['meson']['minimum'] == '1.3.0'


def test_multiple_candidates_select_lowest_compatible_not_first_path(tmp_path):
    (tmp_path / 'package.json').write_text('{"engines":{"node":">=20.10.0 <23.0.0"}}')
    candidates = [
        {'path': '/old/node.exe', 'version': '18.19.0'},
        {'path': '/newer/node.exe', 'version': '22.2.0'},
        {'path': '/middle/node.exe', 'version': '20.11.0'},
    ]
    rows = sdk.evaluate_requirements(tmp_path, candidate_provider=lambda tool: candidates)
    assert rows[0]['status'] == 'compatible'
    assert rows[0]['selected_path'] == '/middle/node.exe'
    assert rows[0]['candidate_count'] == 3


def test_explicit_sdk_selection_is_validated_against_detected_candidates(tmp_path):
    (tmp_path / 'package.json').write_text('{"engines":{"node":">=20.0.0 <23.0.0"}}')
    candidates = [{'path': '/sdk/node20.exe', 'version': '20.10.0'},
                  {'path': '/sdk/node22.exe', 'version': '22.0.0'}]
    good = sdk.evaluate_requirements(tmp_path, candidate_provider=lambda tool: candidates,
                                     selected_paths={'node': '/sdk/node22.exe'})
    bad = sdk.evaluate_requirements(tmp_path, candidate_provider=lambda tool: candidates,
                                    selected_paths={'node': '/outside/node.exe'})
    assert good[0]['status'] == 'compatible' and good[0]['selected_path'] == '/sdk/node22.exe'
    assert bad[0]['status'] == 'selection_invalid'


def test_prerelease_sdk_does_not_satisfy_stable_minimum(tmp_path):
    (tmp_path / '.nvmrc').write_text('20.0.0')
    rows = sdk.evaluate_requirements(tmp_path, candidate_provider=lambda tool: [
        {'path': '/sdk/node.exe', 'version': '20.0.0-rc.1'}])
    assert rows[0]['status'] == 'version_mismatch'


def test_selected_sdk_environment_is_private_and_path_precedes_existing(tmp_path):
    original = {'PATH': '/system/bin', 'OTHER': 'keep'}
    sdk_dir = tmp_path / 'sdk' / 'node' / 'bin'
    sdk_dir.mkdir(parents=True)
    rows = [{'tool': 'node', 'status': 'compatible', 'selected_path': str(sdk_dir / 'node.exe'),
             'selected_version': '22.0.0'}]
    env = sdk.apply_selected_toolchains(original, rows)
    assert env['PATH'].split(os.pathsep)[0] == str(sdk_dir)
    assert env['OTHER'] == 'keep'
    assert original['PATH'] == '/system/bin'


def test_sdk_selection_file_roundtrip(tmp_path):
    path = tmp_path / 'settings' / 'sdk-selections.json'
    sdk.save_selections({'node': '/sdk/node.exe', 'rustc': '/sdk/rustc.exe'}, path)
    assert sdk.load_selections(path) == {'node': '/sdk/node.exe', 'rustc': '/sdk/rustc.exe'}


def test_resolve_project_toolchains_blocks_unverified_declared_sdk(tmp_path):
    (tmp_path / 'go.mod').write_text('go 1.23.0')
    result = sdk.resolve_project_toolchains(tmp_path, {'PATH': '/bin'},
        candidate_provider=lambda tool: [{'path': '/sdk/go.exe', 'version': '1.22.0'}])
    assert result['ready'] is False
    assert result['failures'][0]['status'] == 'version_mismatch'


def test_generic_exe_sdk_binding_rejects_unsatisfied_requirements(tmp_path):
    import generic_exe
    (tmp_path / '.nvmrc').write_text('22.0.0')
    def resolver(root, env, **kwargs):
        return {'ready': False, 'requirements': [], 'failures': [
            {'tool': 'node', 'status': 'missing', 'detail': 'Araç kurulu değil.'}], 'environment': env}
    with pytest.raises(ValueError, match='SDK gereksinimleri doğrulanamadı'):
        generic_exe.resolve_project_sdk_environment(tmp_path, {'PATH': '/bin'}, resolver=resolver)


def test_semver_upper_bound_is_enforced_for_project_engines(tmp_path):
    (tmp_path / 'package.json').write_text('{"engines":{"node":">=20.0.0 <22.0.0"}}')
    candidates = [
        {'path': '/sdk/node18.exe', 'version': '18.19.0'},
        {'path': '/sdk/node20.exe', 'version': '20.12.0'},
        {'path': '/sdk/node22.exe', 'version': '22.1.0'},
    ]
    row = sdk.evaluate_requirements(tmp_path, candidate_provider=lambda tool: candidates)[0]
    assert row['status'] == 'compatible'
    assert row['maximum_exclusive'] == '22.0.0'
    assert row['selected_path'] == '/sdk/node20.exe'


def test_maven_and_gradle_wrapper_versions_become_toolchain_constraints(tmp_path):
    (tmp_path / '.mvn' / 'wrapper').mkdir(parents=True)
    (tmp_path / '.mvn' / 'wrapper' / 'maven-wrapper.properties').write_text(
        'distributionUrl=https://repo.maven.apache.org/maven2/org/apache/maven/apache-maven/3.9.9/apache-maven-3.9.9-bin.zip\n')
    (tmp_path / 'gradle' / 'wrapper').mkdir(parents=True)
    (tmp_path / 'gradle' / 'wrapper' / 'gradle-wrapper.properties').write_text(
        'distributionUrl=https\\://services.gradle.org/distributions/gradle-8.10.2-bin.zip\n')
    req = sdk.detect_requirements(tmp_path)
    assert req['maven']['minimum'] == '3.9.9' and req['maven']['exact_version'] == '3.9.9'
    assert req['gradle']['minimum'] == '8.10.2' and req['gradle']['exact_version'] == '8.10.2'


def test_generic_build_plan_uses_packpilot_selected_global_gradle_not_project_wrapper(tmp_path):
    from packpilot_core.modules.generic_build_plan import plan_candidate
    (tmp_path / 'build.gradle.kts').write_text('plugins {}')
    (tmp_path / 'gradlew.bat').write_text('@echo off\n')
    plan = plan_candidate(tmp_path, tmp_path / 'out')
    assert plan['engine'] == 'Gradle'
    assert plan['steps'][0] == ['gradle.bat', 'build']


def test_generic_build_plan_maven_uses_global_maven_not_wrapper(tmp_path):
    from packpilot_core.modules.generic_build_plan import plan_candidate
    (tmp_path / 'pom.xml').write_text('<project/>')
    (tmp_path / 'mvnw.cmd').write_text('@echo off\n')
    plan = plan_candidate(tmp_path, tmp_path / 'out')
    assert plan['engine'] == 'Maven'
    assert plan['steps'][0] == ['mvn.cmd', '-B', 'package']


def test_toolchain_runner_executes_fixed_args_without_shell():
    import sys
    from packpilot_core.services.toolchain_center import run_tool_command
    result = run_tool_command(sys.executable, ('--version',), timeout=8)
    assert result.returncode == 0
    assert 'Python' in result.stdout


def test_windows_only_toolchain_probes_never_claim_linux_pe_acceptance():
    import os
    if os.name == 'nt':
        pytest.skip('Windows-specific real compiler acceptance belongs to the Windows job.')
    from packpilot_core.services.toolchain_center import check_architecture_compatibility
    for tool in ('cmake', 'meson', 'flutter', 'dart', 'iscc', 'makensis', 'wix'):
        result = check_architecture_compatibility(tool, 'x64')
        assert result.get('verified') is not True
        assert result.get('compatible') is not True


def test_generic_exe_sdk_binding_applies_selected_environment(tmp_path):
    import generic_exe
    sdk_dir = tmp_path / 'node' / 'bin'
    sdk_dir.mkdir(parents=True)
    (tmp_path / '.nvmrc').write_text('20.0.0')
    def resolver(root, env, **kwargs):
        return {'ready': True, 'requirements': [{'tool': 'node', 'status': 'compatible',
                'selected_path': str(sdk_dir / 'node.exe'), 'selected_version': '20.5.0'}],
                'selected': {'node': {'path': str(sdk_dir / 'node.exe'), 'version': '20.5.0'}},
                'failures': [], 'environment': {'PATH': str(sdk_dir) + os.pathsep + env['PATH']}}
    env, result = generic_exe.resolve_project_sdk_environment(tmp_path, {'PATH': '/system/bin'}, resolver=resolver)
    assert env['PATH'].split(os.pathsep)[0] == str(sdk_dir)
    assert result['selected']['node']['version'] == '20.5.0'


def test_full_patch_nvmrc_pin_requires_exact_sdk_version(tmp_path):
    (tmp_path / '.nvmrc').write_text('20.10.0')
    candidates = [{'path': '/sdk/node-later.exe', 'version': '20.11.0'},
                  {'path': '/sdk/node-exact.exe', 'version': '20.10.0'}]
    row = sdk.evaluate_requirements(tmp_path, candidate_provider=lambda tool: candidates)[0]
    assert row['status'] == 'compatible'
    assert row['exact_version'] == '20.10.0'
    assert row['selected_path'] == '/sdk/node-exact.exe'


def test_build_cache_key_is_independent_of_temporary_workspace_path(tmp_path):
    first_root = tmp_path / 'one'
    second_root = tmp_path / 'two'
    for root in (first_root, second_root):
        root.mkdir()
        (root / 'Cargo.toml').write_text('[package]\nname="demo"\nversion="1.0.0"\n[dependencies]\ntauri={version="2.0.0"}\n')
        (root / 'Cargo.lock').write_text('version=3\n')
        (root / 'build-windows.ps1').write_text('param([string]$Version)\n')
    args = NS(target_architecture='x64', architecture=None, delivery_identity={'app_id': 'demo'},
              package_format='portable', delivery_mode='portable_exe', name='Demo', publisher='Test',
              package_customization={}, recipe='build', entry='', features=[], build_profile='release',
              framework_version='')
    def make(root):
        recipe = {'script': root / 'build-windows.ps1', 'rust_native': True, 'recipe': 'demo'}
        context, _, _ = build_distribution_context(root, original_source_sha256=H,
            source_transform_sha256='b' * 64, target_version='1.0.1', technology='rust',
            args=args, environment={'CARGO_BUILD_TARGET': 'x86_64-pc-windows-msvc'},
            sdk_resolution={'selected': {'rustc': {'version': '1.80.0', 'path': '/sdk/rustc.exe'}}},
            recipe=recipe, release_binding={'repository_id': 7, 'repository': 'owner/repo'})
        return compute_distribution_key(context)
    assert make(first_root) == make(second_root)


def test_alternative_version_ranges_fail_closed(tmp_path):
    (tmp_path / 'package.json').write_text('{"engines":{"node":"^18.0.0 || ^20.0.0"}}')
    rows = sdk.evaluate_requirements(tmp_path, candidate_provider=lambda tool: [
        {'path': '/sdk/node.exe', 'version': '20.1.0'}])
    assert rows[0]['status'] == 'invalid_constraint'


def test_run_tool_command_rejects_control_characters_in_path():
    from packpilot_core.services.toolchain_center import run_tool_command
    with pytest.raises(ValueError, match='kontrol karakteri'):
        run_tool_command('bad\npath.exe', ('--version',))
