"""r441: Generic nested PowerShell build script discovery, AST parameter parsing,
-Version override, Portable -SkipInstaller support, and operation journal logging."""
import json
import os
from pathlib import Path
import struct
import pytest

from packpilot_core.services.powershell_script_inspector import (
    inspect_powershell_parameters,
    declared_version_parameter_from_info,
    supports_skip_installer,
    supports_skip_tests,
    parameter_names,
    discover_build_scripts,
    discover_build_script_paths,
)


def _minimal_pe_bytes() -> bytes:
    mz = bytearray(0x120)
    mz[0:2] = b'MZ'
    struct.pack_into('<I', mz, 0x3C, 0x80)
    mz[0x80:0x84] = b'PE\x00\x00'
    struct.pack_into('<H', mz, 0x84, 0x8664)  # x64
    struct.pack_into('<H', mz, 0x94, 0xF0)
    struct.pack_into('<H', mz, 0x98, 0x20B)   # PE32+
    return bytes(mz)


CMDLET_SCRIPT = """#requires -Version 5.1
<#
  Custom Windows build script
#>
[CmdletBinding()]
param(
    [string]$Version,
    [switch]$SkipInstaller
)
Write-Host "Building $Version"
"""


@pytest.mark.parametrize('use_ast', [True, False])
def test_cmdletbinding_version_without_default_and_skip_installer(use_ast):
    info = inspect_powershell_parameters(CMDLET_SCRIPT, use_powershell_ast=use_ast)
    if os.name == 'nt' and use_ast:
        assert info['parser'] == 'powershell-ast'
    else:
        assert info['parser'] == 'static-parser'
    assert info['has_cmdlet_binding'] is True
    assert declared_version_parameter_from_info(info) == 'Version'
    assert supports_skip_installer(info) == 'SkipInstaller'
    assert parameter_names(info) == ['Version', 'SkipInstaller']
    version_meta = next(p for p in info['parameters'] if p['name'] == 'Version')
    assert version_meta['has_default'] is False
    assert version_meta['is_switch'] is False


@pytest.mark.parametrize('use_ast', [True, False])
def test_case_insensitive_and_multi_attribute_parameters(use_ast):
    script = """
[CmdletBinding(PositionalBinding=$false)]
param(
    [Parameter(Mandatory=$false)]
    [ValidateNotNullOrEmpty()]
    [string]$version,
    [switch]$skipinstaller,
    [switch]$SKIPTESTS
)
"""
    info = inspect_powershell_parameters(script, use_powershell_ast=use_ast)
    assert info['has_cmdlet_binding'] is True
    assert declared_version_parameter_from_info(info) == 'version'
    assert supports_skip_installer(info) == 'skipinstaller'
    assert supports_skip_tests(info) == 'SKIPTESTS'


def test_unsupported_script_without_version_remains_locked():
    script = """
[CmdletBinding()]
param(
    [string]$Configuration = 'Release',
    [switch]$SkipInstaller
)
"""
    from expert_recipe_preview import windows_version_facts
    facts = windows_version_facts(script)
    assert facts['version_editable'] is False
    assert facts['version_parameter'] is None
    assert facts['skip_installer_parameter'] == 'SkipInstaller'


def test_switch_named_version_is_rejected_for_version_override():
    script = """
[CmdletBinding()]
param(
    [switch]$Version
)
"""
    info = inspect_powershell_parameters(script, use_powershell_ast=False)
    assert declared_version_parameter_from_info(info) is None


def test_nested_build_script_discovery_and_exclusions(tmp_path):
    script = tmp_path / 'desktop-next' / 'packaging' / 'build-rust-windows.ps1'
    script.parent.mkdir(parents=True)
    script.write_text(CMDLET_SCRIPT, encoding='utf-8')
    # Ignored directories must not trigger ambiguity
    ignored = tmp_path / 'node_modules' / 'pkg' / 'build-windows.ps1'
    ignored.parent.mkdir(parents=True)
    ignored.write_text(CMDLET_SCRIPT, encoding='utf-8')

    found = discover_build_scripts(tmp_path)
    assert found == [script.resolve()]

    paths = discover_build_script_paths([
        'README.md',
        'desktop-next/packaging/build-rust-windows.ps1',
        'node_modules/pkg/build-windows.ps1',
        'target/release/build-windows.ps1',
    ])
    assert paths == ['desktop-next/packaging/build-rust-windows.ps1']


def test_nested_rust_tauri_project_enables_version_override_in_preview(tmp_path):
    """Generic nested Rust/Tauri project with CmdletBinding -Version script is version-editable."""
    from expert_recipe_preview import preview
    from expert_project_profile import inspect_profile

    tauri = tmp_path / 'desktop-next' / 'src-tauri'
    (tauri / 'src').mkdir(parents=True)
    (tauri / 'Cargo.toml').write_text(
        '[package]\nname = "sample-desktop"\nversion = "2.1.0"\nedition = "2021"\n'
        '[dependencies]\ntauri = "2"\n',
        encoding='utf-8',
    )
    (tauri / 'src' / 'main.rs').write_text('fn main() {}\n', encoding='utf-8')
    (tauri / 'tauri.conf.json').write_text(
        json.dumps({'productName': 'SampleDesktop', 'version': '2.1.0'}),
        encoding='utf-8',
    )
    ps = tmp_path / 'desktop-next' / 'packaging' / 'build-rust-windows.ps1'
    ps.parent.mkdir(parents=True)
    ps.write_text(CMDLET_SCRIPT, encoding='utf-8')

    hint = preview(tmp_path)
    assert hint['version_editable'] is True
    assert hint['version_parameter'] == 'Version'
    assert hint['skip_installer_parameter'] == 'SkipInstaller'
    assert hint['build_script'] == 'desktop-next/packaging/build-rust-windows.ps1'

    profile = inspect_profile(str(tmp_path), mode='computer', include_icon=False)
    assert profile.get('_version_editable') is True


def test_payload_build_passes_version_and_skip_installer_in_portable_mode_with_journal_logs(tmp_path, monkeypatch, capsys):
    import project_windows_payload
    monkeypatch.setattr("shutil.which", lambda name: "powershell.exe" if name == "powershell.exe" else None)
    import source_postbuild_bridge

    ps = tmp_path / 'desktop-next' / 'packaging' / 'build-rust-windows.ps1'
    ps.parent.mkdir(parents=True)
    ps.write_text(CMDLET_SCRIPT, encoding='utf-8')

    plan = project_windows_payload.discover(tmp_path)
    assert plan is not None
    assert plan['version_parameter'] == 'Version'
    assert plan['skip_installer_parameter'] == 'SkipInstaller'
    assert plan['has_cmdlet_binding'] is True

    captured_cmds = []

    from tests.fixtures.pe_structure_fixture import structured_pe

    def fake_run(command, cwd, **kwargs):
        captured_cmds.append(list(command))
        dist = Path(cwd) / 'dist'
        dist.mkdir(exist_ok=True)
        (dist / 'SampleApp.exe').write_bytes(structured_pe())

    monkeypatch.setattr(source_postbuild_bridge, 'verify_setup_version_information', lambda *a, **k: None)

    exe, dist = project_windows_payload.build(
        tmp_path, plan, '3.4.0', dict(os.environ), run=fake_run, portable_only=True
    )
    assert exe.name == 'SampleApp.exe'
    assert captured_cmds
    cmd = captured_cmds[0]
    assert '-Version' in cmd
    assert cmd[cmd.index('-Version') + 1] == '3.4.0'
    assert '-SkipInstaller' in cmd

    out = capsys.readouterr().out
    assert 'SOURCE_BUILD_SCRIPT_DETECTED=' in out
    assert 'SOURCE_BUILD_SCRIPT_INVOCATION=' in out
    assert 'desktop-next/packaging/build-rust-windows.ps1' in out
    assert '"skip_installer_used": true' in out

    # Non-portable build passes -Version but does NOT pass -SkipInstaller
    (dist / 'SampleApp.exe').unlink()
    dist.rmdir()
    captured_cmds.clear()
    project_windows_payload.build(
        tmp_path, plan, '3.4.0', dict(os.environ), run=fake_run, portable_only=False
    )
    cmd2 = captured_cmds[0]
    assert '-Version' in cmd2
    assert '-SkipInstaller' not in cmd2


def test_payload_build_rejects_version_change_when_script_lacks_version_param(tmp_path, monkeypatch):
    import project_windows_payload
    monkeypatch.setattr("shutil.which", lambda name: "powershell.exe" if name == "powershell.exe" else None)

    ps = tmp_path / 'packaging' / 'build-windows.ps1'
    ps.parent.mkdir(parents=True)
    ps.write_text('$AppVersion = "1.2.0"\nWrite-Host $AppVersion\n', encoding='utf-8')

    plan = project_windows_payload.discover(tmp_path)
    assert plan is not None
    assert plan['version_parameter'] is None
    with pytest.raises(ValueError, match='sürüm değişikliğini desteklemiyor'):
        project_windows_payload.build(
            tmp_path, plan, '2.0.0', dict(os.environ), run=lambda *a, **k: None
        )


def test_local_source_clear_button_shows_and_clears_selected_source(tmp_path):
    """Expert Mode and Automatic Mode show a 'Kaldır' button next to the local source field
    and clicking it clears the selected local source cleanly."""
    import os
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication
    import main

    app = QApplication.instance() or QApplication([])
    win = main.MainWindow()
    try:
        # Initially hidden when no local source is selected
        assert hasattr(win, 'expert_source_clear_button')
        assert hasattr(win, 'automatic_source_clear_button')
        assert win.expert_source_clear_button.text() == 'Kaldır'
        assert win.automatic_source_clear_button.text() == 'Kaldır'
        assert win.expert_source_clear_button.isHidden()
        assert win.automatic_source_clear_button.isHidden()

        sample_dir = tmp_path / 'my-local-app'
        sample_dir.mkdir()
        (sample_dir / 'main.py').write_text('print("ok")\n', encoding='utf-8')
        assert win._accept_expert_local_source(str(sample_dir)) is True
        app.processEvents()
        assert win.expert_source_path.text().strip() != ''
        assert not win.expert_source_clear_button.isHidden()
        assert not win.automatic_source_clear_button.isHidden()
        assert win.expert_source_clear_button.width() <= 100
        assert win.automatic_source_clear_button.width() <= 100

        win.expert_source_clear_button.click()
        app.processEvents()
        assert win.expert_source_path.text() == ''
        assert win.automatic_source_path.text() == ''
        assert win.expert_source_clear_button.isHidden()
        assert win.automatic_source_clear_button.isHidden()
        assert not win._local_source_folders
        assert not win._local_source_entries
    finally:
        win.close()
        app.processEvents()


def test_nested_rust_tauri_with_cli_driven_iss_does_not_abort_tests_or_cargo_adapter(tmp_path):
    """A nested build-rust-windows.ps1 paired with an .iss lacking hardcoded OutputDir/OutputBaseFilename
    must NOT crash Step 2 ('Windows tarifi açık bir çıktı klasörü ve EXE adı belirtmeli') or hijack
    the native Rust/Tauri adapter, while still exposing -Version and -SkipInstaller metadata."""
    import source_windows_recipe
    import project_windows_payload
    from expert_recipe_preview import preview

    tauri = tmp_path / 'desktop-next' / 'src-tauri'
    (tauri / 'src').mkdir(parents=True)
    (tauri / 'Cargo.toml').write_text(
        '[package]\nname = "sample-rust-app"\nversion = "0.1.0"\nedition = "2021"\n'
        '[dependencies]\ntauri = "2"\n',
        encoding='utf-8',
    )
    (tauri / 'src' / 'main.rs').write_text('fn main() {}\n', encoding='utf-8')
    (tauri / 'tauri.conf.json').write_text(
        json.dumps({'productName': 'SampleRustApp', 'version': '0.1.0'}),
        encoding='utf-8',
    )
    pkg = tmp_path / 'desktop-next' / 'packaging'
    pkg.mkdir(parents=True)
    (pkg / 'build-rust-windows.ps1').write_text(CMDLET_SCRIPT, encoding='utf-8')
    # .iss omits OutputDir (passed via ISCC /O on CLI)
    (pkg / 'installer.iss').write_text(
        '[Setup]\nAppName=SampleRustApp\nAppVersion=0.1.0\nAppPublisher=TestPub\n',
        encoding='utf-8',
    )

    assert source_windows_recipe.discover(tmp_path) is None
    assert project_windows_payload.discover(tmp_path) is None
    hint = preview(tmp_path)
    assert hint['version_editable'] is True
    assert hint['version_parameter'] == 'Version'
    assert hint['skip_installer_parameter'] == 'SkipInstaller'


def test_payload_build_accepts_fresh_setup_exe_in_release_subdir_without_root_dist(tmp_path, monkeypatch, capsys):
    """When a project's build-windows.ps1 compiles a fresh Setup EXE under <subdir>/release/
    instead of root dist/, project_windows_payload.build accepts the fresh PE-verified Setup
    and marks script_produced_setup=True (without re-wrapping in Inno Setup)."""
    import project_windows_payload
    monkeypatch.setattr("shutil.which", lambda name: "powershell.exe" if name == "powershell.exe" else None)
    import source_postbuild_bridge
    from tests.fixtures.pe_structure_fixture import structured_pe

    ps = tmp_path / 'build-windows.ps1'
    ps.write_text(CMDLET_SCRIPT, encoding='utf-8')

    plan = project_windows_payload.discover(tmp_path)
    assert plan is not None

    def fake_run(command, cwd, **kwargs):
        rel_dir = Path(cwd) / 'desktop-next' / 'release'
        rel_dir.mkdir(parents=True, exist_ok=True)
        (rel_dir / 'SampleApp-0.1.1-Setup-x64.exe').write_bytes(structured_pe())

    monkeypatch.setattr(source_postbuild_bridge, 'verify_setup_version_information', lambda *a, **k: None)

    exe, out_dir = project_windows_payload.build(
        tmp_path, plan, '0.1.1', dict(os.environ), run=fake_run, portable_only=False
    )
    assert exe.name == 'SampleApp-0.1.1-Setup-x64.exe'
    assert out_dir == (tmp_path / 'desktop-next' / 'release').resolve()
    assert plan.get('script_produced_setup') is True
    assert 'SOURCE_BUILD_SCRIPT_OUTPUT=' in capsys.readouterr().out

# This suite controls repository startup and project registration itself.
OWNS_PROJECT_SETUP = True
