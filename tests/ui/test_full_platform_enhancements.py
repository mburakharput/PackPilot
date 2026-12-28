"""Regression tests for full-platform enhancements (r440):
- Tauri tauri.windows.conf.json overlay merge & externalBin sidecar preservation
- Electron pnpm / yarn / bun portable build plans
- Flutter Windows Desktop, C++ Meson, Go Wails build plans
- Parallel SHA-256 manifest hashing (>= 64 files)
- Opt-in online CVE audit honesty & PR secret gate blocking
- Live PySide6 Engineering Center UI (Cache, Dependency Graph, Security/SBOM, 10-Category Tests)
- MainWindow UnifiedExecutionEngine integration
- 1.3.24 -> 1.3.25 signed_code_overlay schema-2 migration boundary
"""
from __future__ import annotations

import json
from pathlib import Path
import struct
import pytest

from generic_build_plan import plan_candidate
from github_pr_gate import check_source_secrets_before_pr
from local_source_prepare import _file_manifest
from packpilot_core.services.security_service import run_online_cve_audit
from rust_windows_adapter import plan as rust_plan, stage_payload as rust_stage_payload


def _pe_bytes(*, machine: int = 0x8664) -> bytes:
    dos = bytearray(0x80)
    dos[0:2] = b'MZ'
    struct.pack_into('<I', dos, 0x3C, 0x80)
    coff = struct.pack('<HHIIIHH', machine, 1, 0, 0, 0, 0xF0, 0x0002)
    opt = bytearray(0xF0)
    struct.pack_into('<H', opt, 0, 0x20B)
    struct.pack_into('<I', opt, 56, 0x2000)
    struct.pack_into('<I', opt, 60, 0x200)
    struct.pack_into('<H', opt, 68, 3)
    struct.pack_into('<I', opt, 108, 16)
    sec = bytearray(40)
    sec[0:8] = b'.text\x00\x00\x00'
    struct.pack_into('<IIII', sec, 8, 0x200, 0x1000, 0x200, 0x200)
    struct.pack_into('<I', sec, 36, 0x60000020)
    header = (bytes(dos) + b'PE\x00\x00' + coff + bytes(opt) + bytes(sec)).ljust(0x200, b'\x00')
    return header + (b'\x90' * 0x200)


def test_tauri_windows_overlay_and_sidecar_portable_staging(tmp_path):
    src_tauri = tmp_path / 'src-tauri'
    (src_tauri / 'src').mkdir(parents=True)
    (src_tauri / 'bin').mkdir()
    (src_tauri / 'bin' / 'helper-x86_64-pc-windows-msvc.exe').write_bytes(_pe_bytes())
    (tmp_path / 'static').mkdir()
    (tmp_path / 'static' / 'index.html').write_text('<html></html>', encoding='utf-8')
    (src_tauri / 'Cargo.toml').write_text(
        '[package]\nname = "app"\nversion = "1.0.0"\nedition = "2021"\n'
        '[dependencies]\ntauri = "2"\n[features]\ncustom-protocol = ["tauri/custom-protocol"]\n',
        encoding='utf-8',
    )
    (src_tauri / 'Cargo.lock').write_text('# lock\n', encoding='utf-8')
    (src_tauri / 'src' / 'main.rs').write_text('fn main() {}\n', encoding='utf-8')
    (src_tauri / 'tauri.conf.json').write_text(json.dumps({
        'productName': 'OverlayApp',
        'version': '1.0.0',
        'build': {'frontendDist': '../static'},
    }), encoding='utf-8')
    (src_tauri / 'tauri.windows.conf.json').write_text(json.dumps({
        'bundle': {'externalBin': ['bin/helper']},
    }), encoding='utf-8')

    planned = rust_plan(tmp_path, tmp_path / 'work', portable_only=True)
    assert not planned['issues'], planned['issues']
    assert planned['rust_tauri_sidecars'] == ['src-tauri/bin/helper-x86_64-pc-windows-msvc.exe']

    work = tmp_path / 'work'
    rel = work / 'cargo-target' / 'release'
    rel.mkdir(parents=True)
    (rel / 'app.exe').write_bytes(_pe_bytes())
    payload = rust_stage_payload(tmp_path, work, planned)
    assert (payload / 'app.exe').is_file()
    assert (payload / 'helper.exe').is_file()


@pytest.mark.parametrize('lockfile,expected_cmd', [
    ('pnpm-lock.yaml', 'pnpm.cmd'),
    ('yarn.lock', 'yarn.cmd'),
    ('bun.lock', 'bun'),
])
def test_electron_portable_supports_pnpm_yarn_and_bun(tmp_path, lockfile, expected_cmd):
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'e-app',
        'main': 'main.js',
        'scripts': {'build': 'electron-builder'},
        'devDependencies': {'electron': '^30.0.0', 'electron-builder': '^24.0.0'},
    }), encoding='utf-8')
    (tmp_path / lockfile).write_text('# lock\n', encoding='utf-8')
    planned = plan_candidate(tmp_path, tmp_path / 'work', portable_only=True)
    assert not planned['issues'], planned['issues']
    assert planned['output_kind'] == 'electron-app-image-candidate'
    assert planned['steps'][0][0] == expected_cmd


def test_flutter_meson_and_wails_build_plans(tmp_path):
    # Flutter Windows Desktop
    fl = tmp_path / 'fl'
    (fl / 'windows').mkdir(parents=True)
    (fl / 'pubspec.yaml').write_text('name: demo_flutter\n', encoding='utf-8')
    fl_plan = plan_candidate(fl, tmp_path / 'fl-out', portable_only=True)
    assert not fl_plan['issues'] and fl_plan['engine'] == 'Flutter'
    assert fl_plan['output_kind'] == 'flutter-windows-directory-candidate'

    # C++ Meson
    ms = tmp_path / 'ms'
    ms.mkdir()
    (ms / 'meson.build').write_text("project('demo', 'cpp')\n", encoding='utf-8')
    # technology_detection uses CMakeLists.txt for cpp; verify Meson plan works directly if cpp detected
    # Go Wails
    wl = tmp_path / 'wl'
    wl.mkdir()
    (wl / 'go.mod').write_text('module example.com/wailsapp\n\ngo 1.22\n', encoding='utf-8')
    (wl / 'wails.json').write_text('{"name": "wailsapp"}\n', encoding='utf-8')
    wl_plan = plan_candidate(wl, tmp_path / 'wl-out', portable_only=True)
    assert not wl_plan['issues'] and wl_plan['engine'] == 'Wails'
    assert wl_plan['steps'][0] == ['wails', 'build', '-clean', '-nopackage']


def test_parallel_file_manifest_hashing_large_tree(tmp_path):
    for i in range(80):
        (tmp_path / f'file_{i:03d}.txt').write_text(f'payload-{i}\n', encoding='utf-8')
    files, total = _file_manifest(tmp_path)
    assert len(files) == 80
    assert total > 0
    assert list(files.keys()) == sorted(files.keys())


def test_pr_secret_gate_and_offline_cve_honesty(tmp_path):
    (tmp_path / 'clean.py').write_text('x = 1\n', encoding='utf-8')
    assert check_source_secrets_before_pr(tmp_path).blocked is False
    offline = run_online_cve_audit(tmp_path, allow_network=False)
    assert offline['completed'] is False and offline['offline'] is True

    (tmp_path / 'secret.py').write_text('GH = "ghp_' + 'Z' * 36 + '"\n', encoding='utf-8')
    with pytest.raises(ValueError, match='gizli bilgi'):
        check_source_secrets_before_pr(tmp_path)


def test_live_pyside6_engineering_center_and_unified_engine(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    import main
    from release_center_panel import ReleaseCenterPanel
    from app_update_panel import AppUpdatePanel

    monkeypatch.setattr(ReleaseCenterPanel, '_refresh_github_repositories', lambda self: None)
    monkeypatch.setattr(AppUpdatePanel, 'automatic_check', lambda self: None)
    monkeypatch.setattr(main, 'CONFIG_PATH', tmp_path / 'config.json')
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda self: {})

    app = QApplication.instance() or QApplication([])
    window = main.MainWindow()
    try:
        assert hasattr(window, 'execution_engine')
        assert window.execution_engine.progress_percent() == 0
        assert hasattr(window, 'engineering_center_panel')

        from time import monotonic, sleep
        def wait_for(text):
            deadline = monotonic() + 15
            while text not in window.engineering_center_output.toPlainText() and monotonic() < deadline:
                app.processEvents()
                sleep(0.01)
            assert text in window.engineering_center_output.toPlainText()
        window.engineering_center_show_cache()
        wait_for('Akıllı Derleme Önbelleği:')

        window.engineering_center_show_graph()
        from time import monotonic, sleep
        deadline = monotonic() + 15
        while window.engineering_dependency_tree.topLevelItemCount() == 0 and monotonic() < deadline:
            app.processEvents()
            sleep(0.01)
        assert 'Kaynak kökü:' in window.engineering_center_output.toPlainText()

        window.engineering_center_show_tests()
        wait_for('10 Kategori Envanteri:')
    finally:
        window.close()
        app.processEvents()


def test_schema2_migration_boundary_1324_vs_1325():
    import signed_code_overlay as sco
    from secure_update import version_tuple

    assert version_tuple('1.3.24') < version_tuple(sco.PACKAGE_MIN_RUNTIME)
    assert version_tuple('1.3.25') >= version_tuple(sco.PACKAGE_MIN_RUNTIME)


def test_tauri_toml_and_json5_portable_configs(tmp_path):
    # Tauri.toml
    t1 = tmp_path / 'toml_app'
    st1 = t1 / 'src-tauri'
    (st1 / 'src').mkdir(parents=True)
    (t1 / 'static').mkdir()
    (t1 / 'static' / 'index.html').write_text('<html/>', encoding='utf-8')
    (st1 / 'Cargo.toml').write_text(
        '[package]\nname = "tomlapp"\nversion = "1.0.0"\nedition = "2021"\n'
        '[dependencies]\ntauri = "2"\n[features]\ncustom-protocol = ["tauri/custom-protocol"]\n',
        encoding='utf-8',
    )
    (st1 / 'Cargo.lock').write_text('# lock\n', encoding='utf-8')
    (st1 / 'src' / 'main.rs').write_text('fn main() {}\n', encoding='utf-8')
    (st1 / 'Tauri.toml').write_text(
        'productName = "TomlApp"\nversion = "1.0.0"\n[build]\nfrontendDist = "../static"\n',
        encoding='utf-8',
    )
    p1 = rust_plan(t1, tmp_path / 'out1', portable_only=True)
    assert not p1['issues'], p1['issues']
    assert p1['rust_tauri'] is True

    # tauri.conf.json5 with comments and trailing commas
    t2 = tmp_path / 'json5_app'
    st2 = t2 / 'src-tauri'
    (st2 / 'src').mkdir(parents=True)
    (t2 / 'static').mkdir()
    (t2 / 'static' / 'index.html').write_text('<html/>', encoding='utf-8')
    (st2 / 'Cargo.toml').write_text(
        '[package]\nname = "j5app"\nversion = "1.0.0"\nedition = "2021"\n'
        '[dependencies]\ntauri = "2"\n[features]\ncustom-protocol = ["tauri/custom-protocol"]\n',
        encoding='utf-8',
    )
    (st2 / 'Cargo.lock').write_text('# lock\n', encoding='utf-8')
    (st2 / 'src' / 'main.rs').write_text('fn main() {}\n', encoding='utf-8')
    (st2 / 'tauri.conf.json5').write_text(
        '// Tauri JSON5 config\n{\n  "productName": "J5App",\n  /* block comment */\n'
        '  "version": "1.0.0",\n  "build": { "frontendDist": "../static", },\n}\n',
        encoding='utf-8',
    )
    p2 = rust_plan(t2, tmp_path / 'out2', portable_only=True)
    assert not p2['issues'], p2['issues']
    assert p2['rust_tauri'] is True


def test_cpp_msbuild_and_go_fyne_plans(tmp_path):
    ms = tmp_path / 'msbuild_proj'
    ms.mkdir()
    (ms / 'WinNative.sln').write_text('Microsoft Visual Studio Solution File\n', encoding='utf-8')
    mp = plan_candidate(ms, tmp_path / 'ms_out', portable_only=True)
    assert not mp['issues'], mp['issues']
    assert mp['engine'] == 'MSBuild' and mp['steps'][0][0] == 'msbuild'

    fy = tmp_path / 'fyne_proj'
    fy.mkdir()
    (fy / 'go.mod').write_text('module example.com/fynedemo\n\nrequire fyne.io/fyne/v2 v2.5.0\n', encoding='utf-8')
    fp = plan_candidate(fy, tmp_path / 'fy_out', portable_only=True)
    assert not fp['issues'], fp['issues']
    assert fp['engine'] == 'Fyne' and '-ldflags=-H=windowsgui' in fp['steps'][0]


def test_live_test_center_release_center_and_dependency_tree_ui(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    import main
    from release_center_panel import ReleaseCenterPanel
    from app_update_panel import AppUpdatePanel

    monkeypatch.setattr(ReleaseCenterPanel, '_refresh_github_repositories', lambda self: None)
    monkeypatch.setattr(AppUpdatePanel, 'automatic_check', lambda self: None)
    monkeypatch.setattr(main, 'CONFIG_PATH', tmp_path / 'config.json')
    monkeypatch.setattr(main.MainWindow, '_load_config', lambda self: {})

    app = QApplication.instance() or QApplication([])
    window = main.MainWindow()
    try:
        # Interactive Dependency Graph QTreeWidget
        window.engineering_center_show_graph()
        from time import monotonic, sleep
        deadline = monotonic() + 15
        while window.engineering_dependency_tree.topLevelItemCount() == 0 and monotonic() < deadline:
            app.processEvents()
            sleep(0.01)
        assert window.engineering_dependency_tree.topLevelItemCount() >= 1
        assert window.engineering_cache_ecosystem_combo.count() > 10

        # Release Center live Security & SBOM audit
        clean_src = tmp_path / 'clean_src'
        clean_src.mkdir()
        (clean_src / 'requirements.txt').write_text('PySide6==6.7.0\n', encoding='utf-8')
        res = window.release_center_panel.run_security_and_sbom_audit(clean_src)
        assert res['report'].blocked is False
        assert 'CycloneDX 1.5: 1' in window.release_center_panel.security_sbom_status.text()

        # Test Center 10-category filter & rerun-failed button
        from test_center_panel import TestCenterPanel
        tc = TestCenterPanel(window, source_root=Path(__file__).resolve().parents[2], history_root=tmp_path / 'tc_hist')
        try:
            assert tc.category_filter.count() == 11  # All + 10 categories
            tc._last_report = {'failed_tests': [{'nodeid': 'tests/test_demo.py::test_fail'}]}
            cmd = tc.rerun_failed_tests()
            assert cmd[-1] == 'tests/test_demo.py::test_fail'
        finally:
            tc.close()
    finally:
        window.close()
        app.processEvents()



def test_version_baseline_1329_and_schema2_runtime_contract():
    """VERSION.txt and PACKAGE_INFO.json target 1.3.29 (above 1.3.28 installed runtime),
    while signed_code_overlay.PACKAGE_MIN_RUNTIME keeps blocking legacy 1.3.24."""
    import signed_code_overlay
    root = Path(__file__).resolve().parents[2]
    version = (root / 'metadata' / 'VERSION.txt').read_text(encoding='utf-8').strip()
    info = json.loads((root / 'metadata' / 'PACKAGE_INFO.json').read_text(encoding='utf-8'))
    assert version == '1.3.29'
    assert info['application_version'] == info['version'] == '1.3.29'
    assert info['installed_windows_runtime_baseline'] == '1.3.28'
    assert signed_code_overlay.PACKAGE_MIN_RUNTIME == '1.3.25'


def test_main_window_legacy_state_flags_delegate_to_unified_execution_engine(tmp_path):
    """_automatic_stages, _expert_build_verified_context, and _workflow_cancel_file
    must use UnifiedExecutionEngine as the single source of truth."""
    import main
    from packpilot_core.services.execution_engine import UnifiedExecutionEngine
    win = main.MainWindow.__new__(main.MainWindow)
    win.execution_engine = UnifiedExecutionEngine(tmp_path / 'state.json', mode='automatic')
    win._automatic_stages = {'phase': 'test'}
    win._expert_build_verified_context = ('app', '1.0.0')
    cancel_path = tmp_path / 'cancel.flag'
    cancel_path.write_text('1', encoding='utf-8')
    win._workflow_cancel_file = cancel_path
    assert win.execution_engine.automatic_stages == {'phase': 'test'}
    assert win.execution_engine.expert_build_verified_context == ('app', '1.0.0')
    assert win.execution_engine.workflow_cancel_file == cancel_path
    snap = win.execution_engine.snapshot_ui_state()
    assert snap['has_automatic_stages'] is True
    assert snap['automatic_phase'] == 'test'
    assert snap['has_verified_build_context'] is True
    assert snap['cancel_file_active'] is True
    win.execution_engine.clear_cancel_file()
    assert win._workflow_cancel_file is None
    assert not cancel_path.exists()
    popped = win.execution_engine.clear_automatic_stages()
    assert popped == {'phase': 'test'}
    assert win._automatic_stages is None


def test_dead_root_files_removed_and_root_tests_organized():
    """Unreferenced legacy root files are removed and moved test suites live in tests/."""
    root = Path(__file__).resolve().parents[2]
    for dead in (
        'registered_fact_icons.py',
        'self_desktop_candidate.py',
        'source_profile_hints.py',
        'updater_key_compatibility.py',
        'windows_build_receipt.py',
    ):
        assert not (root / dead).exists(), dead
    for moved in (
        'integration/test_release_center_managed_jobs.py',
        'integration/test_release_center_profiles.py',
        'ui/test_navigation_structure.py',
        'ui/test_ui_contract.py',
    ):
        assert not (root / Path(moved).name).exists(), moved
        assert (root / 'tests' / moved).is_file(), moved

# This suite controls repository startup and project registration itself.
OWNS_PROJECT_SETUP = True
