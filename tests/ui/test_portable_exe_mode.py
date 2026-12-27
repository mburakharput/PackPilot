"""Comprehensive regression tests for Portable EXE ('portable_exe') production mode."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct
import pytest

from build_contracts import (
    CONTRACT_OUTPUTS,
    DELIVERABLES,
    resolve_contract,
    validate_contract_record,
    validate_output_inventory,
)
from candidate_validation import verify_candidate
from contract_job_runtime import freeze_job, generic_setup_gate, load_frozen_job
from delivery_mode_policy import (
    LABELS,
    MODES,
    choose_delivery,
    current_generic_capabilities,
    is_portable_exe_mode,
    mode_description,
    saved_mode,
    store_mode,
)
from delivery_output_engine import (
    produce_verified_delivery,
    resolve_verified_build_contract,
    verified_delivery_plan,
)
from generic_build_plan import plan_candidate
from portable_exe_support import (
    OUTPUT_KIND_EXECUTABLE_WITH_DEPS,
    OUTPUT_KIND_PORTABLE_FOLDER,
    OUTPUT_KIND_SINGLE_EXE,
    check_webview2_runtime,
    classify_portable_output,
    describe_portable_preview,
    detect_dotnet_single_file,
    detect_dotnet_ui_kind,
    detect_python_qt,
    format_portable_completion_summary,
    stage_portable_delivery,
)
from rust_windows_adapter import plan as rust_plan, stage_payload as rust_stage_payload


def _minimal_pe_bytes(*, machine: int = 0x8664, dll: bool = False) -> bytes:
    """Create a minimal structurally valid Windows PE/COFF header (x64 by default)."""
    dos = bytearray(0x80)
    dos[0:2] = b'MZ'
    struct.pack_into('<I', dos, 0x3C, 0x80)
    characteristics = 0x2002 if dll else 0x0002
    coff = struct.pack('<HHIIIHH', machine, 1, 0, 0, 0, 0xF0, characteristics)
    opt = bytearray(0xF0)
    struct.pack_into('<H', opt, 0, 0x20B)  # PE32+
    struct.pack_into('<I', opt, 56, 0x2000)  # SizeOfImage
    struct.pack_into('<I', opt, 60, 0x200)  # SizeOfHeaders
    struct.pack_into('<H', opt, 68, 3)  # Subsystem CUI
    struct.pack_into('<I', opt, 108, 16)  # NumberOfRvaAndSizes
    sec = bytearray(40)
    sec[0:8] = b'.text\x00\x00\x00'
    struct.pack_into('<IIII', sec, 8, 0x200, 0x1000, 0x200, 0x200)
    struct.pack_into('<I', sec, 36, 0x60000020)
    header = bytes(dos) + b'PE\x00\x00' + coff + bytes(opt) + bytes(sec)
    header = header.ljust(0x200, b'\x00')
    return header + (b'\x90' * 0x200)


# 1. Policy, persistence, backward compatibility & existing 5 modes
def test_portable_mode_registered_in_exact_order_and_description():
    assert [code for _, code in LABELS] == [
        'auto', 'portable_exe', 'delta', 'patch_exe', 'full', 'full_patch'
    ]
    assert LABELS[1] == ('Yalnızca Çalıştırılabilir EXE (Portable)', 'portable_exe')
    assert 'portable_exe' in MODES
    assert is_portable_exe_mode('portable_exe') is True
    assert is_portable_exe_mode('full') is False
    expected_desc = (
        'Uygulama doğrudan çalıştırılabilir biçimde derlenir. '
        'Kurulum paketi ve güncelleme yaması oluşturulmaz. '
        'Gerekli çalışma zamanı ve kaynak dosyaları korunur.'
    )
    assert mode_description('portable_exe') == expected_desc


def test_portable_mode_save_reload_and_legacy_profile_compat():
    config = {}
    store_mode(config, 'portable_exe')
    assert saved_mode(config) == 'portable_exe'
    store_mode(config, 'full', 'legacy-app')
    store_mode(config, 'portable_exe', 'portable-app')
    assert saved_mode(config, 'legacy-app') == 'full'
    assert saved_mode(config, 'portable-app') == 'portable_exe'
    assert saved_mode(config, 'unconfigured-app') == 'portable_exe'

    # Legacy config with no portable_exe key still loads safely
    legacy = {'package_delivery_default': 'full', 'package_delivery_modes': {'old': 'delta'}}
    assert saved_mode(legacy) == 'full'
    assert saved_mode(legacy, 'old') == 'delta'
    assert saved_mode({'package_delivery_default': 'corrupt-value'}) == 'auto'


def test_legacy_three_key_evidence_and_fail_closed_portable():
    legacy_evidence = {'full': True, 'delta': False, 'patch_exe': False}
    assert choose_delivery('auto', legacy_evidence) == ('full',)
    assert choose_delivery('full', legacy_evidence) == ('full',)
    # Fail-closed when portable_exe is not verified in evidence
    with pytest.raises(ValueError):
        choose_delivery('portable_exe', legacy_evidence)
    with pytest.raises(ValueError):
        choose_delivery('portable_exe', {**legacy_evidence, 'portable_exe': False})
    assert choose_delivery('portable_exe', {**legacy_evidence, 'portable_exe': True}) == ('portable_exe',)


def test_portable_contract_and_generic_gate_without_setup_or_patch():
    assert 'PORTABLE_EXE_ONLY' in CONTRACT_OUTPUTS
    assert DELIVERABLES['portable_exe'] == ('portable-exe',)
    assert generic_setup_gate('portable_exe') == ('portable_exe',)
    assert generic_setup_gate('full') == ('full',)
    assert generic_setup_gate('auto') == ('full',)
    for unsupported in ('delta', 'patch_exe', 'full_patch'):
        with pytest.raises(ValueError):
            generic_setup_gate(unsupported)

    # Works without base_version, old_root, updater, or GitHub
    contract = resolve_verified_build_contract(
        'portable_exe', app_id='local-app', target_version='1.2.3'
    )
    assert contract.effective == 'PORTABLE_EXE_ONLY'
    assert contract.outputs == ('portable_exe',)
    assert contract.required_assets == ('portable-exe',)
    assert contract.base_version is None
    frozen = freeze_job(contract)
    loaded = load_frozen_job(frozen.record())
    assert loaded.contract == contract
    assert validate_contract_record(contract.record()) == contract


def test_portable_delivery_engine_never_triggers_setup_or_delta(tmp_path):
    exe = tmp_path / 'MyApp.exe'
    exe.write_bytes(_minimal_pe_bytes())
    plan = verified_delivery_plan('portable_exe')
    assert plan == ('portable_exe',)
    full_called = False
    def _forbidden_full():
        nonlocal full_called
        full_called = True
        return exe
    out = produce_verified_delivery(plan, full_builder=_forbidden_full, portable_builder=lambda: exe)
    assert out == (exe,)
    assert full_called is False


# 2. Rust, Cargo Workspace, and Tauri 1 & 2 Portable EXE
def test_rust_cargo_workspace_target_selection_for_portable(tmp_path):
    (tmp_path / 'Cargo.toml').write_text(
        '[workspace]\nmembers = ["crates/app-a", "crates/app-b"]\n', encoding='utf-8'
    )
    (tmp_path / 'Cargo.lock').write_text('# lock\n', encoding='utf-8')
    for crate in ('app-a', 'app-b'):
        cdir = tmp_path / 'crates' / crate
        (cdir / 'src').mkdir(parents=True)
        (cdir / 'Cargo.toml').write_text(
            f'[package]\nname = "{crate}"\nversion = "1.0.0"\nedition = "2021"\n', encoding='utf-8'
        )
        (cdir / 'src' / 'main.rs').write_text('fn main() {}\n', encoding='utf-8')

    ambiguous = rust_plan(tmp_path, tmp_path / 'out', portable_only=True)
    assert ambiguous['selection_required'] is True
    assert len(ambiguous['recipe_candidates']) == 2

    selected = rust_plan(
        tmp_path, tmp_path / 'out', selected_recipe='crates/app-b/Cargo.toml#app-b', portable_only=True
    )
    assert not selected['issues']
    assert selected['output_kind'] == 'rust-windows-payload-candidate'
    assert selected['steps'][0][:4] == ['cargo', 'build', '--locked', '--release']
    assert '--bin' in selected['steps'][0] and 'app-b' in selected['steps'][0]


def test_tauri_v2_portable_plan_preserves_resources_and_disables_bundler(tmp_path):
    src_tauri = tmp_path / 'src-tauri'
    (src_tauri / 'src').mkdir(parents=True)
    (tmp_path / 'dist').mkdir()
    (tmp_path / 'dist' / 'index.html').write_text('<html></html>', encoding='utf-8')
    (src_tauri / 'resources').mkdir()
    (src_tauri / 'resources' / 'config.json').write_text('{"ok": true}', encoding='utf-8')
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'tauri-app',
        'scripts': {'typecheck': 'tsc --noEmit', 'test': 'vitest run', 'build': 'vite build'},
    }), encoding='utf-8')
    (tmp_path / 'package-lock.json').write_text('{}', encoding='utf-8')
    (src_tauri / 'Cargo.toml').write_text(
        '[package]\nname = "tauri-app"\nversion = "2.1.0"\nedition = "2021"\n'
        '[dependencies]\ntauri = "2"\n[features]\ncustom-protocol = ["tauri/custom-protocol"]\n',
        encoding='utf-8',
    )
    (src_tauri / 'Cargo.lock').write_text('# lock\n', encoding='utf-8')
    (src_tauri / 'src' / 'main.rs').write_text('fn main() {}\n', encoding='utf-8')
    (src_tauri / 'tauri.conf.json').write_text(json.dumps({
        'productName': 'TauriApp',
        'version': '2.1.0',
        'build': {'beforeBuildCommand': 'npm run build', 'frontendDist': '../dist'},
        'bundle': {'resources': ['resources/config.json']},
    }), encoding='utf-8')

    planned = plan_candidate(tmp_path, tmp_path / 'work', portable_only=True)
    assert not planned['issues'], planned['issues']
    assert planned['rust_tauri'] is True
    assert planned['portable_only'] is True
    # Includes npm ci, typecheck, test, build, and cargo build --release (NO cargo tauri build installer!)
    assert ['npm.cmd', 'ci'] in planned['steps']
    assert ['npm.cmd', 'run', 'typecheck'] in planned['steps']
    assert ['npm.cmd', 'test'] in planned['steps']
    assert ['npm.cmd', 'run', 'build'] in planned['steps']
    cargo_cmd = planned['steps'][-1]
    assert cargo_cmd[:4] == ['cargo', 'build', '--locked', '--release']
    assert 'tauri' not in cargo_cmd[:2]
    assert ('src-tauri/resources/config.json', None) in planned['rust_tauri_resources']

    # Simulate release binary and verify stage_payload preserves EXE + Tauri resource
    work = tmp_path / 'work'
    rel_dir = work / 'cargo-target' / 'release'
    rel_dir.mkdir(parents=True)
    (rel_dir / 'tauri-app.exe').write_bytes(_minimal_pe_bytes())
    payload = rust_stage_payload(tmp_path, work, planned)
    assert (payload / 'tauri-app.exe').is_file()
    assert (payload / 'src-tauri' / 'resources' / 'config.json').is_file()

    wv2 = check_webview2_runtime()
    assert set(wv2) == {'available', 'version', 'checked', 'message'}


# 3. Electron, .NET, Go, C++, Python detection & planning
def test_electron_portable_plan_uses_unpacked_dir_not_installer(tmp_path):
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'electron-app',
        'main': 'main.js',
        'scripts': {'build': 'electron-builder'},
        'devDependencies': {'electron': '^30.0.0', 'electron-builder': '^24.0.0'},
    }), encoding='utf-8')
    (tmp_path / 'package-lock.json').write_text('{}', encoding='utf-8')
    planned = plan_candidate(tmp_path, tmp_path / 'work', portable_only=True)
    assert not planned['issues']
    assert planned['output_kind'] == 'electron-app-image-candidate'
    assert '--dir' in planned['steps'][-1]
    assert '--publish' in planned['steps'][-1]


def test_go_and_dotnet_portable_detection(tmp_path):
    go_dir = tmp_path / 'go-proj'
    go_dir.mkdir()
    (go_dir / 'go.mod').write_text('module example.com/mytool\n\ngo 1.22\n', encoding='utf-8')
    (go_dir / 'main.go').write_text('package main\nfunc main() {}\n', encoding='utf-8')
    go_plan = plan_candidate(go_dir, tmp_path / 'go-out', portable_only=True)
    assert not go_plan['issues']
    assert go_plan['engine'] == 'Go'
    assert go_plan['output_kind'] == 'go-build-directory-candidate'
    assert go_plan['steps'][0][0] == 'go' and 'mytool.exe' in go_plan['steps'][0][-2]

    csproj = tmp_path / 'WinApp.csproj'
    csproj.write_text('<Project><PropertyGroup><UseWPF>true</UseWPF><PublishSingleFile>true</PublishSingleFile></PropertyGroup></Project>', encoding='utf-8')
    assert detect_dotnet_single_file(csproj) is True
    assert detect_dotnet_ui_kind(csproj) == '.NET / WPF'

    winforms = tmp_path / 'FormsApp.csproj'
    winforms.write_text('<Project><PropertyGroup><UseWindowsForms>true</UseWindowsForms></PropertyGroup></Project>', encoding='utf-8')
    assert detect_dotnet_single_file(winforms) is False
    assert detect_dotnet_ui_kind(winforms) == '.NET / WinForms'


def test_python_qt_detection_and_preview(tmp_path):
    (tmp_path / 'requirements.txt').write_text('PySide6==6.7.0\n', encoding='utf-8')
    assert detect_python_qt(tmp_path) is True
    preview = describe_portable_preview(
        technology='Python', app_name='QtDemo', version='1.0.0',
        output_dir=str(tmp_path), source_path=str(tmp_path),
    )
    assert preview['output_type'] == 'Taşınabilir uygulama klasörü'
    assert 'PySide6' in preview['dependencies'] or 'Qt' in preview['dependencies']


# 4. Single EXE vs Portable App Folder staging, DLL preservation, SHA-256 & fail-closed validation
def test_stage_portable_single_exe_and_folder_preserves_dlls_and_sha256(tmp_path):
    out_root = tmp_path / 'out'
    out_root.mkdir()

    # Single EXE case
    single_src = tmp_path / 'single'
    single_src.mkdir()
    single_exe = single_src / 'SoloApp.exe'
    single_exe.write_bytes(_minimal_pe_bytes())
    staged_single = stage_portable_delivery(
        artifact=single_exe, payload_dir=single_src, output_root=out_root,
        app_name='SoloApp', version='1.0.0', architecture='x64', technology='rust',
    )
    assert staged_single['output_kind'] == OUTPUT_KIND_SINGLE_EXE
    assert staged_single['output_kind_label'] == 'Tek dosya EXE'
    assert staged_single['portable_dir'] is None
    assert staged_single['target_exe'].is_file()
    assert staged_single['exe_sha256'] == hashlib.sha256(single_exe.read_bytes()).hexdigest()

    # Multi-file folder case (EXE + DLL + plugin + resources preserved)
    multi_src = tmp_path / 'multi'
    (multi_src / 'plugins').mkdir(parents=True)
    multi_exe = multi_src / 'QtApp.exe'
    multi_exe.write_bytes(_minimal_pe_bytes())
    (multi_src / 'Qt6Core.dll').write_bytes(_minimal_pe_bytes(dll=True))
    (multi_src / 'plugins' / 'qwindows.dll').write_bytes(_minimal_pe_bytes(dll=True))
    (multi_src / 'resources.json').write_text('{"theme":"dark"}', encoding='utf-8')

    staged_dir = stage_portable_delivery(
        artifact=multi_exe, payload_dir=multi_src, output_root=out_root,
        app_name='QtApp', version='2.0.0', architecture='x64', technology='python',
    )
    assert staged_dir['output_kind'] in (OUTPUT_KIND_PORTABLE_FOLDER, OUTPUT_KIND_EXECUTABLE_WITH_DEPS)
    assert staged_dir['portable_dir'] is not None
    assert (staged_dir['portable_dir'] / 'QtApp.exe').is_file()
    assert (staged_dir['portable_dir'] / 'Qt6Core.dll').is_file()
    assert (staged_dir['portable_dir'] / 'plugins' / 'qwindows.dll').is_file()
    assert (staged_dir['portable_dir'] / 'resources.json').is_file()
    assert staged_dir['file_count'] == 4
    assert len(staged_dir['inventory']) == 4

    # Completion summary contains required fields
    summary = format_portable_completion_summary(
        {
            'sha256': staged_dir['exe_sha256'],
            'tests_passed': True,
            'delivery': {'architecture': 'x64'},
            'portable_delivery': {
                'output_kind_label': staged_dir['output_kind_label'],
                'portable_dir': str(staged_dir['portable_dir']),
                'exe_size': staged_dir['exe_size'],
            },
        },
        staged_dir['target_exe'],
    )
    for token in ('Çıktı türü:', 'EXE yolu:', 'Çıktı klasörü:', 'Dosya boyutu:', 'Mimari: x64',
                  'SHA-256:', 'Test sonucu: Geçti', 'Kurulum paketi: Uygulanmadı', 'Güncelleme yaması: Uygulanmadı'):
        assert token in summary


def test_corrupt_or_non_pe_exe_rejected_fail_closed(tmp_path):
    out_root = tmp_path / 'out'
    out_root.mkdir()
    fake = tmp_path / 'Broken.exe'
    fake.write_bytes(b'not a PE file at all')
    with pytest.raises(ValueError):
        stage_portable_delivery(
            artifact=fake, payload_dir=None, output_root=out_root,
            app_name='Broken', version='1.0.0', architecture='x64', technology='python',
        )


def test_verified_result_receipt_supports_portable_folder_and_detects_tampering(tmp_path):
    from generic_exe import verified_result_receipt

    out_root = tmp_path / 'out'
    out_root.mkdir()
    src = tmp_path / 'app'
    (src / 'assets').mkdir(parents=True)
    exe = src / 'Demo.exe'
    exe.write_bytes(_minimal_pe_bytes())
    (src / 'assets' / 'data.txt').write_text('hello', encoding='utf-8')

    staged = stage_portable_delivery(
        artifact=exe, payload_dir=src, output_root=out_root,
        app_name='Demo', version='1.0.0', architecture='x64', technology='dotnet',
    )
    receipts = out_root / '.pilotage-receipts'
    receipts.mkdir()
    (receipts / (staged['target_dir'].name + '.json')).write_text(json.dumps({
        'artifact': staged['target_exe'].name,
        'sha256': staged['exe_sha256'],
        'delivery_mode': 'portable_exe',
        'portable_delivery': {key: staged[key] for key in ('inventory', 'inventory_sha256', 'entry', 'file_count', 'exe_size', 'output_kind')},
        'delivery': {'format': 'portable', 'architecture': 'x64'},
        'version': '1.0.0',
    }), encoding='utf-8')

    path, receipt = verified_result_receipt(
        {'artifact': str(staged['target_exe']), 'sha256': staged['exe_sha256']}
    )
    assert path == staged['target_exe']
    assert receipt['delivery_mode'] == 'portable_exe'

    # Tampering must fail closed
    staged['target_exe'].write_bytes(_minimal_pe_bytes() + b'tampered')
    with pytest.raises(ValueError):
        verified_result_receipt({'artifact': str(staged['target_exe']), 'sha256': staged['exe_sha256']})


def test_cancel_checkpoint_raises_interrupted(tmp_path):
    from types import SimpleNamespace
    from generic_exe import check_cancel

    cancel_file = tmp_path / 'cancel.flag'
    cancel_file.write_text('stop', encoding='utf-8')
    with pytest.raises(InterruptedError):
        check_cancel(SimpleNamespace(cancel_file=cancel_file))


def test_gui_expert_and_auto_mode_portable_exe_dropdown_description_and_preview(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QComboBox, QLabel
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
        # Auto mode dropdown includes portable_exe in 2nd slot
        auto_combo = window.automatic_delivery_mode
        assert [auto_combo.itemData(i) for i in range(auto_combo.count())] == [
            'auto', 'portable_exe', 'delta', 'patch_exe', 'full', 'full_patch'
        ]
        auto_combo.setCurrentIndex(auto_combo.findData('portable_exe'))
        assert 'Kurulum paketi ve güncelleme yaması oluşturulmaz' in window.automatic_delivery_mode_hint.text()
        assert 'Algılanan teknoloji:' in window.automatic_portable_preview.text()
        assert 'Çıktı türü:' in window.automatic_portable_preview.text()
        assert hasattr(window, 'result_launch_button')
        assert window.result_launch_button.text() == 'Uygulamayı çalıştır'

        # Expert mode customization panel dropdown, hint, and preview
        expert_combo = window.findChild(QComboBox, 'packageCustomizeDeliveryMode')
        assert expert_combo is not None
        assert [expert_combo.itemData(i) for i in range(expert_combo.count())] == [
            'auto', 'portable_exe', 'delta', 'patch_exe', 'full', 'full_patch'
        ]
        expert_combo.setCurrentIndex(expert_combo.findData('portable_exe'))
        expert_hint = window.findChild(QLabel, 'packageCustomizeDeliveryModeHint')
        expert_preview = window.findChild(QLabel, 'packageCustomizePortablePreview')
        assert expert_hint is not None and 'doğrudan çalıştırılabilir biçimde derlenir' in expert_hint.text()
        assert expert_preview is not None and 'Uygulanacak testler:' in expert_preview.text()
    finally:
        window.close()
        app.processEvents()


def test_rust_tauri_test_inputs_never_calls_get_on_plan_function(tmp_path):
    """Regression for AttributeError: 'function' object has no attribute 'get' in test_inputs."""
    from rust_windows_adapter import test_inputs
    from project_test_receipts import describe_inputs

    src_tauri = tmp_path / 'src-tauri'
    (src_tauri / 'src').mkdir(parents=True)
    (tmp_path / 'dist').mkdir()
    (tmp_path / 'dist' / 'index.html').write_text('<html></html>', encoding='utf-8')
    (tmp_path / 'package.json').write_text(json.dumps({
        'name': 'tauri-repro',
        'version': '1.0.0',
        'scripts': {'build': 'vite build', 'test': 'vitest run'},
    }), encoding='utf-8')
    (tmp_path / 'package-lock.json').write_text('{}', encoding='utf-8')
    (src_tauri / 'Cargo.toml').write_text(
        '[package]\nname = "tauri-repro"\nversion = "1.0.0"\nedition = "2021"\n'
        '[dependencies]\ntauri = "2"\n[features]\ncustom-protocol = ["tauri/custom-protocol"]\n',
        encoding='utf-8',
    )
    (src_tauri / 'Cargo.lock').write_text('# lock\n', encoding='utf-8')
    (src_tauri / 'src' / 'main.rs').write_text('fn main() {}\n', encoding='utf-8')
    (src_tauri / 'tauri.conf.json').write_text(json.dumps({
        'productName': 'TauriRepro',
        'version': '1.0.0',
        'build': {'beforeBuildCommand': 'npm run build', 'frontendDist': '../dist'},
    }), encoding='utf-8')

    cmd, files = test_inputs(tmp_path)
    assert cmd[:2] == ['cargo', 'test']
    assert any(p.name == 'Cargo.toml' for p in files)

    from test_recipes import describe as describe_test_recipe
    recipe = describe_test_recipe(tmp_path, 'generic-project', '')
    assert recipe['mode'] in ('cargo-tests', 'cargo-node-tests')
    described = describe_inputs(tmp_path)
    assert isinstance(described, dict) and len(described['recipe_sha256']) == 64


def test_end_to_end_rust_tauri_portable_build_to_verified_exe(tmp_path, monkeypatch, capsys):
    """Full generic_exe._build pipeline for Rust/Tauri Portable EXE without Setup or Patch."""
    from types import SimpleNamespace
    import generic_exe
    import generic_build_plan
    import native_metadata
    import packaging_contract

    src = tmp_path / 'tauri-proj'
    src_tauri = src / 'src-tauri'
    (src_tauri / 'src').mkdir(parents=True)
    (src_tauri / 'resources').mkdir()
    (src_tauri / 'resources' / 'settings.json').write_text('{"portable": true}', encoding='utf-8')
    (src / 'package.json').write_text(json.dumps({
        'name': 'tauri-e2e',
        'version': '1.4.0',
        'scripts': {'typecheck': 'tsc --noEmit', 'test': 'vitest run', 'build': 'vite build'},
    }), encoding='utf-8')
    (src / 'package-lock.json').write_text('{}', encoding='utf-8')
    (src_tauri / 'Cargo.toml').write_text(
        '[package]\nname = "tauri-e2e"\nversion = "1.4.0"\nedition = "2021"\n'
        '[dependencies]\ntauri = "2"\n[features]\ncustom-protocol = ["tauri/custom-protocol"]\n',
        encoding='utf-8',
    )
    (src_tauri / 'Cargo.lock').write_text('# lock\n', encoding='utf-8')
    (src_tauri / 'src' / 'main.rs').write_text('fn main() {}\n', encoding='utf-8')
    (src_tauri / 'tauri.conf.json').write_text(json.dumps({
        'productName': 'TauriE2E',
        'version': '1.4.0',
        'build': {'beforeBuildCommand': 'npm run build', 'frontendDist': '../dist'},
        'bundle': {'resources': ['resources/settings.json']},
    }), encoding='utf-8')
    out = tmp_path / 'out'
    out.mkdir()

    executed_commands = []
    monkeypatch.setattr(generic_build_plan, 'check_plan_tools', lambda _plan: {
        'ready': True,
        'found': [
            {'tool': 'npm.cmd', 'stage': 1, 'path': 'npm.cmd'},
            {'tool': 'cargo', 'stage': 4, 'path': 'cargo'},
            {'tool': 'rustc', 'stage': 1, 'path': 'rustc'},
            {'tool': 'node', 'stage': 1, 'path': 'node'},
        ],
        'missing': [],
        'blocked_by': None,
    })

    def fake_run(command, cwd, **kwargs):
        executed_commands.append(list(command))
        if command[:3] == ['npm.cmd', 'run', 'build']:
            (Path(cwd) / 'dist').mkdir(exist_ok=True)
            (Path(cwd) / 'dist' / 'index.html').write_text('<html>ok</html>', encoding='utf-8')
        elif command[:2] == ['cargo', 'build']:
            target_idx = command.index('--target-dir')
            target_dir = Path(command[target_idx + 1]) / 'release'
            target_dir.mkdir(parents=True, exist_ok=True)
            (target_dir / 'tauri-e2e.exe').write_bytes(_minimal_pe_bytes())

    # The fake compiler emits a structural PE without resources. Exercise
    # the adapter's version gate with a simulated resource reader.
    def synthetic_version(path, plan, *, app_executable=False):
        assert app_executable and plan['version'] == '1.4.0' and path.is_file()
        return {'productversion': '1.4.0'}
    monkeypatch.setattr('source_postbuild_bridge.verify_setup_version_information', synthetic_version)
    monkeypatch.setattr(generic_exe, 'run', fake_run)
    monkeypatch.setattr(generic_exe, 'completed_project_checks', lambda _a, _s, _e: True)
    monkeypatch.setattr(native_metadata, 'ensure_generated_identity',
                        lambda exe, meta, icon, work_root=None: {'pe_machine_architecture': 'x64'})
    monkeypatch.setattr(packaging_contract, 'verify_pe_metadata',
                        lambda exe, meta, alternate_version=None: {
                            'version': meta['version'], 'publisher': meta['publisher'],
                            'embedded_icon': True, 'pe_machine_architecture': 'x64',
                        })

    args = SimpleNamespace(
        source=src, github=None, entry=None, recipe=None, expected_commit=None,
        component=None, test_only=False, inspect_only=False, preflight_build=False,
        reuse_test_evidence=False, require_test_evidence=False, output=out,
        managed_jobs=None, use_suite_source_identity=True, source_recipe_jobs=None,
        name='TauriE2E', icon=None, publisher='TestPub', version='1.4.0',
        project_url='', app_id='', signing_config=None, signing_app=None,
        license_file=None, package_format='portable', delivery_mode='portable_exe',
        customization_json=None, approved_setup=None, approved_setup_sha256=None,
        window=False, allow_build_tool_downloads=False, authorized=True,
        use_installed_dependencies=False, cancel_file=None, config_file=None,
        input_response_file=None,
    )
    rc = generic_exe._build(args)
    assert rc == 0

    stdout = capsys.readouterr().out
    assert 'KURULUM_ATLANDI=' in stdout
    assert 'YAMA_ATLANDI=' in stdout
    assert 'WEBVIEW2_RUNTIME_STATUS=' in stdout
    assert 'PORTABLE_OUTPUT_SUMMARY=' in stdout
    final_line = next(line for line in reversed(stdout.splitlines()) if line.startswith('FINAL_OUTPUT_VERIFIED='))
    result_payload = json.loads(final_line.split('=', 1)[1])

    verified_exe, receipt = generic_exe.verified_result_receipt(result_payload)
    assert verified_exe.is_file() and verified_exe.suffix.lower() == '.exe'
    assert receipt['delivery_mode'] == 'portable_exe'
    assert receipt['setup_skipped'] is True
    assert receipt['patch_skipped'] is True
    assert receipt['delivery']['format'] == 'portable'
    assert receipt['portable_delivery']['file_count'] == 2
    assert (verified_exe.parent / 'src-tauri' / 'resources' / 'settings.json').is_file()
    # Ensure no Inno Setup / MSI / NSIS or tauri bundler was invoked
    assert not any('iscc' in str(cmd[0]).lower() for cmd in executed_commands)
    assert any(cmd[:4] == ['cargo', 'build', '--locked', '--release'] for cmd in executed_commands)


def test_unexpected_error_logs_file_line_function_and_traceback(monkeypatch, capsys):
    import generic_exe

    def exploding_build(_args):
        return (lambda: None).get('missing')  # Intentional AttributeError

    monkeypatch.setattr(generic_exe, 'build', exploding_build)
    monkeypatch.setattr(
        'sys.argv',
        ['generic_exe.py', '--source', '.', '--output', '.', '--name', 'Demo',
         '--authorized', '--delivery-mode', 'portable_exe'],
    )
    rc = generic_exe.main()
    assert rc == 1
    stderr = capsys.readouterr().err
    assert 'PAKET_HATASI=AttributeError:' in stderr
    assert 'PAKET_HATA_KONUMU=' in stderr
    assert 'exploding_build' in stderr
    assert 'PAKET_HATA_TRACEBACK_BASLANGIC' in stderr
    assert 'Traceback (most recent call last):' in stderr
    assert 'PAKET_HATA_TRACEBACK_BITIS' in stderr



# This suite controls repository startup and project registration itself.
OWNS_PROJECT_SETUP = True
