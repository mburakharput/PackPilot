"""Comprehensive regression suite covering Stages 2–12 of the PackPilot engineering program."""
from __future__ import annotations

import json
from pathlib import Path
import pytest

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from packpilot_core.adapters.registry import ADAPTER_SPECS, detect_detailed_frameworks, evaluate_capability
from packpilot_core.errors import CacheError, IsolationError, RecoveryError, ReleaseError, SecurityError
from packpilot_core.services.build_cache import SmartBuildCache, compute_cache_key
from packpilot_core.services.dependency_graph import analyze_project_graph
from packpilot_core.services.execution_engine import (
    UnifiedExecutionEngine,
    reconcile_interrupted_remote_release,
)
from packpilot_core.services.release_manager import (
    build_channel_and_arch_metadata,
    evaluate_prerelease_checklist,
    generate_changelog_markdown,
    resolve_repository_by_id,
    suggest_semver,
)
from packpilot_core.services.security_service import (
    build_authenticode_sign_command,
    create_key_rotation_attestation,
    generate_cyclonedx_sbom,
    generate_spdx_sbom,
    generate_windows_sandbox_config,
    scan_secrets,
    streaming_sha256,
    verify_key_rotation_attestation,
)
from packpilot_core.services.test_center_service import (
    TEST_CATEGORIES,
    build_rerun_failed_command,
    discover_categorized_tests,
    export_test_report,
)
from packpilot_core.services.toolchain_center import check_architecture_compatibility, probe_tool
from packpilot_core.storage import atomic_write_json, locked_json_update, read_json_safe
from packpilot_core.ui.presenters import (
    format_dependency_graph_preview,
    format_failure_recovery_hint,
    format_security_summary,
    format_toolchain_summary,
)

ROOT = Path(__file__).resolve().parents[2]


# Stage 3: Package architecture + signed_code_overlay schema-2 compatibility
def test_packpilot_core_subpackages_accepted_by_signed_code_overlay():
    import signed_code_overlay as sco

    assert sco.PACKAGE_SCHEMA == 2
    assert sco.PACKAGE_MIN_RUNTIME == '1.3.25'
    files = sco.package_python_files(ROOT)
    rel_paths = {p.relative_to(ROOT).as_posix() for p in files}
    for expected in (
        'packpilot_core/__init__.py',
        'packpilot_core/errors.py',
        'packpilot_core/models.py',
        'packpilot_core/storage.py',
        'packpilot_core/adapters/registry.py',
        'packpilot_core/services/execution_engine.py',
        'packpilot_core/services/dependency_graph.py',
        'packpilot_core/services/security_service.py',
        'packpilot_core/services/build_cache.py',
        'packpilot_core/services/toolchain_center.py',
        'packpilot_core/services/test_center_service.py',
        'packpilot_core/services/release_manager.py',
        'packpilot_core/ui/presenters.py',
    ):
        assert expected in rel_paths


def test_atomic_and_locked_json_storage(tmp_path):
    target = tmp_path / 'state.json'
    atomic_write_json(target, {'count': 1})
    assert read_json_safe(target) == {'count': 1}
    updated = locked_json_update(target, lambda cur: {'count': cur.get('count', 0) + 2})
    assert updated == {'count': 3}
    assert read_json_safe(target) == {'count': 3}


# Stage 4: Unified 8-stage execution engine, invalidation, external EXE signing & remote reconciliation
def test_unified_execution_engine_lifecycle_invalidation_and_external_sign(tmp_path):
    engine = UnifiedExecutionEngine(tmp_path / 'workflow.json', mode='expert')
    assert engine.progress_percent() == 0
    ok, _ = engine.can_run_stage('expert-build')
    assert ok is False

    # Completing without evidence fails closed
    with pytest.raises(RecoveryError):
        engine.record_stage('expert-source', 'completed')

    # Content-bound evidence must exist; a digest-looking string is insufficient.
    from hashlib import sha256
    engine.invalidate_on_change(source_sha256='1' * 64)
    for route in ('expert-source', 'expert-config', 'expert-customize', 'expert-test'):
        proof = tmp_path / (route + '.json')
        proof.write_text(route, encoding='utf-8')
        engine.record_stage(route, 'completed', evidence_path=proof,
                            evidence_sha256=sha256(proof.read_bytes()).hexdigest())
    assert engine.progress_percent() == 50

    invalidated = engine.invalidate_on_change(source_sha256='2' * 64)
    assert 'expert-test' in invalidated and 'expert-source' in invalidated
    assert engine.resumable_stage() == 'expert-source'

    # External observation cannot fabricate upstream proofs or grant release.
    exe = tmp_path / 'App.exe'
    exe.write_bytes(b'test fixture')
    engine.record_external_exe_signature(artifact_path=exe,
        artifact_sha256=sha256(exe.read_bytes()).hexdigest(), signature_verified=True,
        signer_fingerprint='f' * 64)
    states = {s.route: s for s in engine.stage_states()}
    assert states['expert-sign'].status == 'pending'
    assert states['expert-build'].status == 'pending'
    assert not engine.can_run_stage('expert-release')[0]


def test_remote_release_reconciliation_prevents_duplicates():
    expected = {'App-1.0.0-Setup.exe': 'a' * 64, 'update-manifest.json': 'b' * 64}
    assert reconcile_interrupted_remote_release(
        expected_tag='v1.0.0', expected_assets=expected, remote_releases=[]
    )['action'] == 'safe_to_create_draft'

    published = [{'tag_name': 'v1.0.0', 'draft': False, 'assets': []}]
    assert reconcile_interrupted_remote_release(
        expected_tag='v1.0.0', expected_assets=expected, remote_releases=published
    )['action'] == 'do_not_recreate'

    complete_draft = [{
        'tag_name': 'v1.0.0', 'draft': True,
        'assets': [
            {'name': 'App-1.0.0-Setup.exe', 'sha256': 'a' * 64},
            {'name': 'update-manifest.json', 'sha256': 'b' * 64},
        ],
    }]
    assert reconcile_interrupted_remote_release(
        expected_tag='v1.0.0', expected_assets=expected, remote_releases=complete_draft
    )['action'] == 'reuse_verified_draft'

    incomplete_draft = [{'tag_name': 'v1.0.0', 'draft': True, 'assets': [{'name': 'App-1.0.0-Setup.exe'}]}]
    res = reconcile_interrupted_remote_release(
        expected_tag='v1.0.0', expected_assets=expected, remote_releases=incomplete_draft
    )
    assert res['action'] == 'repair_existing_draft'
    assert res['missing_assets'] == ['update-manifest.json']


# Stage 5: Adapters & 8-level capability model
def test_adapter_specs_and_strict_eight_level_capability(tmp_path):
    primary_green = {k for k, v in ADAPTER_SPECS.items() if v.support_status == 'green'}
    assert primary_green == {'python', 'javascript', 'dotnet', 'rust', 'cpp', 'java', 'go', 'flutter'}
    assert set(ADAPTER_SPECS) == {
        'python', 'javascript', 'dotnet', 'rust', 'cpp', 'java', 'go', 'flutter',
        'browser-extension', 'web', 'mobile', 'apple', 'games', 'other',
    }
    # Recognition alone is strictly level 1, never build/release verified
    cap = evaluate_capability('rust', detected=True, build_verified=True)
    assert cap.verified_level == 1
    cap_full = evaluate_capability(
        'rust', detected=True, analyzed=True, toolchain_ready=True,
        tests_verified=True, build_verified=True, package_verified=True,
    )
    assert cap_full.verified_level == 6

    (tmp_path / 'Cargo.toml').write_text('[package]\nname="x"\n[dependencies]\ntauri="2"\naxum="0.7"\n', encoding='utf-8')
    (tmp_path / 'package.json').write_text(json.dumps({'devDependencies': {'vite': '^5.0.0', 'react': '^18.0.0'}}), encoding='utf-8')
    (tmp_path / 'pnpm-lock.yaml').write_text('lockfileVersion: 9\n', encoding='utf-8')
    info = detect_detailed_frameworks(tmp_path)
    assert 'Tauri' in info['frameworks'] and 'Axum' in info['frameworks']
    assert 'Vite' in info['frameworks'] and 'pnpm' in info['package_managers']


# Stage 6: Typed dependency graph (unified Tauri app + composite browser-extension/helper)
def test_dependency_graph_unifies_tauri_and_preserves_composite(tmp_path):
    # Rust + Tauri project must be 1 delivery unit, not 2 separate apps
    tauri = tmp_path / 'tauri_proj'
    (tauri / 'src-tauri').mkdir(parents=True)
    (tauri / 'package.json').write_text(json.dumps({'name': 'ui'}), encoding='utf-8')
    (tauri / 'src-tauri' / 'Cargo.toml').write_text('[package]\nname="backend"\n', encoding='utf-8')
    (tauri / 'src-tauri' / 'tauri.conf.json').write_text(json.dumps({'productName': 'MediDemo'}), encoding='utf-8')
    graph = analyze_project_graph(tauri)
    assert graph.delivery_units == ('MediDemo',)
    roles = {n.role for n in graph.nodes}
    assert {'source-root', 'delivery-unit', 'frontend', 'backend', 'runtime-dependency'} <= roles
    preview = format_dependency_graph_preview(graph)
    assert 'MediDemo' in preview and 'WebView2' in preview

    # Composite project with browser extension + nativeMessaging + helper engine
    comp = tmp_path / 'composite'
    (comp / 'extension').mkdir(parents=True)
    (comp / 'helper').mkdir()
    (comp / 'extension' / 'manifest.json').write_text(json.dumps({
        'manifest_version': 3, 'name': 'CapExt', 'permissions': ['nativeMessaging']
    }), encoding='utf-8')
    cgraph = analyze_project_graph(comp)
    croles = {n.role for n in cgraph.nodes}
    assert {'helper-engine', 'native-module', 'standalone-app'} <= croles


# Stage 7: Secret scanning, SBOM, key rotation attestation, Authenticode, Windows Sandbox
def test_security_service_secrets_sbom_rotation_and_isolation(tmp_path):
    src = tmp_path / 'src'
    src.mkdir()
    (src / 'requirements.txt').write_text('PySide6==6.7.0\n', encoding='utf-8')
    (src / 'app.py').write_text('print("clean")\n', encoding='utf-8')
    clean = scan_secrets(src, offline_mode=True)
    assert clean.blocked is False
    assert clean.cve_scan_completed is False
    assert 'çevrimdışı' in format_security_summary(clean).casefold()

    (src / 'leak.py').write_text('TOKEN = "ghp_' + 'A' * 36 + '"\n', encoding='utf-8')
    leaked = scan_secrets(src)
    assert leaked.blocked is True
    assert any(f.category == 'secret' for f in leaked.findings)

    cdx = generate_cyclonedx_sbom(src, app_name='Demo', version='1.0.0')
    assert cdx['bomFormat'] == 'CycloneDX' and cdx['components'][0]['name'] == 'PySide6'
    spdx = generate_spdx_sbom(src, app_name='Demo', version='1.0.0')
    assert spdx['spdxVersion'] == 'SPDX-2.3' and spdx['packages'][0]['name'] == 'PySide6'

    # Ed25519 key rotation attestation
    old_key = Ed25519PrivateKey.generate()
    new_key = Ed25519PrivateKey.generate()
    other_key = Ed25519PrivateKey.generate()
    old_path = tmp_path / 'old.key'
    old_path.write_bytes(old_key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ))
    old_pub = old_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    new_pub = new_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    other_pub = other_key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    att = create_key_rotation_attestation(old_path, new_pub, app_id='demo-app')
    assert verify_key_rotation_attestation(att, old_pub)['app_id'] == 'demo-app'
    with pytest.raises(SecurityError):
        verify_key_rotation_attestation(att, other_pub)

    # Authenticode command + Windows Sandbox .wsb config
    fake_st = tmp_path / 'signtool.exe'
    fake_st.write_bytes(b'MZ')
    fake_exe = tmp_path / 'App.exe'
    fake_exe.write_bytes(b'MZ')
    cmd = build_authenticode_sign_command(fake_st, fake_exe)
    assert '/tr' in cmd and str(fake_exe) == cmd[-1]

    out = tmp_path / 'out'
    out.mkdir()
    wsb = generate_windows_sandbox_config(source_dir=src, output_dir=out, networking=False, memory_mb=4096)
    assert '<Networking>Disable</Networking>' in wsb and '<ReadOnly>true</ReadOnly>' in wsb
    with pytest.raises(IsolationError):
        generate_windows_sandbox_config(source_dir=src, output_dir=out, memory_mb=256)


# Stage 8: Multi-ecosystem Smart Build Cache
def test_smart_build_cache_integrity_quota_and_corruption(tmp_path):
    cache = SmartBuildCache(tmp_path / 'cache', max_bytes=1024)
    art = tmp_path / 'app.exe'
    art.write_bytes(b'MZ' + b'X' * 200)
    key = compute_cache_key(
        ecosystem='cargo', source_sha256='a' * 64, lockfile_sha256='b' * 64,
        tool_versions={'rustc': '1.85.0'}, architecture='x64', profile='release',
        features=('custom-protocol',),
    )
    entry = cache.put_verified_artifact(key=key, ecosystem='cargo', artifact_path=art, verified=True)
    assert entry.artifact_sha256 == streaming_sha256(art)
    cached = cache.get_verified_artifact(key)
    assert cached is not None and cached.is_file()

    # Corrupting cached file causes fail-closed miss & purge
    cached.write_bytes(b'tampered')
    assert cache.get_verified_artifact(key) is None

    # Unverified artifact rejected
    with pytest.raises(CacheError):
        cache.put_verified_artifact(key=key, ecosystem='cargo', artifact_path=art, verified=False)


# Stage 9: Toolchain Center
def test_toolchain_center_probes_real_python_and_rejects_bad_arch():
    py = probe_tool('python', run_health_check=True)
    assert py.installed is True and py.healthy is True and py.version is not None
    compat = check_architecture_compatibility('python', 'x64')
    assert compat['compatible'] is True
    assert check_architecture_compatibility('python', 'mips')['compatible'] is False
    assert 'Sağlıklı araçlar:' in format_toolchain_summary([py])


# Stage 10: Test Center 10 categories & export
def test_test_center_discovery_and_report_export(tmp_path):
    assert len(TEST_CATEGORIES) == 10
    grouped = discover_categorized_tests(ROOT)
    assert sum(len(v) for v in grouped.values()) > 50
    assert sorted(p for group in grouped.values() for p in group) == sorted(
        p.relative_to(ROOT).as_posix() for p in (ROOT / 'tests').rglob('test_*.py')
        if p.is_file() and not p.is_symlink())
    assert build_rerun_failed_command(['tests/test_a.py::test_1'])[-1] == 'tests/test_a.py::test_1'

    md = export_test_report(tmp_path / 'report.md', passed=10, failed=0, skipped=1, duration_seconds=2.5, fmt='markdown')
    assert 'PackPilot Test Merkezi Raporu' in md.read_text(encoding='utf-8')
    js = export_test_report(tmp_path / 'report.json', passed=10, failed=0, skipped=1, duration_seconds=2.5, fmt='json')
    assert json.loads(js.read_text(encoding='utf-8'))['passed'] == 10


# Stage 11: Release Manager SemVer, changelog, checklist, channels & repo-ID resolution
def test_release_manager_semver_checklist_channels_and_repo_id():
    assert suggest_semver('1.3.24', ['feat(portable): add portable exe'])['suggested'] == '1.4.0'
    assert suggest_semver('1.3.24', ['feat!: breaking change'])['suggested'] == '2.0.0'
    assert suggest_semver('1.3.24', ['fix: windows path resolve'])['suggested'] == '1.3.25'

    notes = generate_changelog_markdown('1.3.25', [{'sha': 'abcdef123456', 'subject': 'Portable EXE desteği'}])
    assert '1.3.25' in notes and 'abcdef1' in notes

    # Never ready_for_publish without explicit user approval
    chk = evaluate_prerelease_checklist(
        source_verified=True, secrets_clean=True, tests_passed=True,
        sha256_verified=True, ed25519_verified=True, key_continuity_verified=True,
        schema1_compatible=True, user_confirmed_publish=False,
    )
    assert chk['ready_for_draft'] is True and chk['ready_for_publish'] is False

    meta = build_channel_and_arch_metadata(
        schema1_manifest={'schema': 1}, channel='beta',
        architectures={'x64': {'name': 'App-x64.exe', 'sha256': 'a' * 64, 'size': 1024}},
    )
    assert meta['schema1_preserved'] is True and meta['channel'] == 'beta'

    resolved = resolve_repository_by_id(998877, [{'id': 998877, 'full_name': 'owner/renamed-repo'}])
    assert resolved['full_name'] == 'owner/renamed-repo'
    with pytest.raises(ReleaseError):
        resolve_repository_by_id(111111, [{'id': 998877, 'full_name': 'owner/renamed-repo'}])
    assert 'Devam edilebilecek aşama:' in format_failure_recovery_hint('Derleme', 'Hata', 'Derleme')
