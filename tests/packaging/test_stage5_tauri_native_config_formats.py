"""Native Tauri NSIS/MSI planning for JSON, JSON5 and TOML configs.

These tests validate static command planning only; they do not execute Cargo,
Tauri CLI, NSIS, WiX or WebView2 on Windows.
"""
import json

import pytest

from rust_windows_adapter import plan
from tests.packaging.test_rust_extended_adapters import project, write, setting


@pytest.mark.parametrize("mode", ["tauri-nsis", "tauri-msi"])
@pytest.mark.parametrize("config_format", ["json5", "toml"])
def test_native_tauri_bundle_accepts_feature_enabled_config_formats(tmp_path, mode, config_format):
    root = project(tmp_path, mode)
    cfg = root / "src-tauri" / "tauri.conf.json"
    cfg.unlink()
    cargo = root / "src-tauri" / "Cargo.toml"

    if config_format == "json5":
        config_name = "tauri.conf.json5"
        config_text = """{
          productName: 'Demo', version: '1.2.3', identifier: 'org.example.demo',
          build: { beforeBuildCommand: 'npm run build', frontendDist: '../dist' },
          bundle: { active: true },
        }"""
        feature = "config-json5"
    else:
        config_name = "Tauri.toml"
        config_text = '''productName = "Demo"
version = "1.2.3"
identifier = "org.example.demo"
[build]
beforeBuildCommand = "npm run build"
frontendDist = "../dist"
[bundle]
active = true
'''
        feature = "config-toml"

    write(root, "src-tauri/" + config_name, config_text)
    cargo_text = cargo.read_text(encoding="utf-8")
    cargo_text = cargo_text.replace('tauri="2"', f'tauri={{version="2",features=["{feature}"]}}')
    cargo_text += f'\n[build-dependencies]\ntauri-build={{version="2",features=["{feature}"]}}\n'
    cargo.write_text(cargo_text, encoding="utf-8")
    setting(root, mode)

    result = plan(root, tmp_path / "work")
    assert not result["issues"], result["issues"]
    assert result["rust_special"]["mode"] == mode
    assert result["rust_special"]["bundle"] == mode.split("-")[1]
    assert result["steps"][-1][:4] == ["cargo", "tauri", "build", "--bundles"]
    assert result["steps"][-1][4] == mode.split("-")[1]
    assert "--config" in result["steps"][-1]
    assert result["steps"][-1][-2:] == ["--", "--locked"]
    assert not (tmp_path / "work").exists()


@pytest.mark.parametrize("config_format,feature", [("json5", "config-json5"), ("toml", "config-toml")])
def test_native_tauri_alternative_format_requires_both_cargo_features(tmp_path, config_format, feature):
    root = project(tmp_path, "tauri-nsis")
    cfg = root / "src-tauri" / "tauri.conf.json"
    cfg.unlink()
    if config_format == "json5":
        write(root, "src-tauri/tauri.conf.json5", "{productName:'Demo',version:'1.2.3',identifier:'org.example.demo',build:{beforeBuildCommand:'npm run build',frontendDist:'../dist'},bundle:{active:true}}")
    else:
        write(root, "src-tauri/Tauri.toml", 'productName="Demo"\nversion="1.2.3"\nidentifier="org.example.demo"\n[build]\nbeforeBuildCommand="npm run build"\nfrontendDist="../dist"\n[bundle]\nactive=true\n')
    cargo = root / "src-tauri" / "Cargo.toml"
    cargo_text = cargo.read_text(encoding="utf-8")
    cargo_text = cargo_text.replace('tauri="2"', 'tauri="2"')
    cargo_text += '\n[build-dependencies]\ntauri-build="2"\n'
    cargo.write_text(cargo_text, encoding="utf-8")
    setting(root, "tauri-nsis")

    result = plan(root, tmp_path / "work")
    assert result["issues"]
    assert any(feature in message and "tauri" in message for message in result["issues"])
    assert result["steps"] == []


def test_native_tauri_bundle_validates_resources_and_external_sidecars(tmp_path):
    from tests.packaging.test_rust_extended_adapters import fake_pe

    root = project(tmp_path, "tauri-nsis")
    config_path = root / "src-tauri" / "tauri.conf.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config["bundle"]["resources"] = ["assets/runtime.json"]
    config["bundle"]["externalBin"] = ["bin/helper"]
    config_path.write_text(json.dumps(config), encoding="utf-8")
    write(root, "src-tauri/assets/runtime.json", '{"mode":"safe"}')
    write(root, "src-tauri/bin/helper-x86_64-pc-windows-msvc.exe", fake_pe(0x8664))

    result = plan(root, tmp_path / "work")
    assert not result["issues"], result["issues"]
    assert result["rust_special"]["resource_count"] == 1
    assert result["rust_special"]["sidecar_count"] == 1
    assert result["rust_special"]["sidecars"] == ["src-tauri/bin/helper-x86_64-pc-windows-msvc.exe"]


def test_native_tauri_bundle_rejects_sidecar_pe_wrong_for_target_triple(tmp_path):
    from tests.packaging.test_rust_extended_adapters import fake_pe

    root = project(tmp_path, "tauri-nsis")
    config_path = root / "src-tauri" / "tauri.conf.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config["bundle"]["externalBin"] = ["bin/helper"]
    config_path.write_text(json.dumps(config), encoding="utf-8")
    write(root, "src-tauri/bin/helper-x86_64-pc-windows-msvc.exe", fake_pe(0x14c))

    result = plan(root, tmp_path / "work")
    assert result["issues"]
    assert any("sidecar PE mimarisi" in message for message in result["issues"])
    assert result["steps"] == []


def test_native_tauri_fixed_webview_runtime_requires_real_payload_files(tmp_path):
    from tests.packaging.test_rust_extended_adapters import fake_pe

    root = project(tmp_path, "tauri-msi")
    config_path = root / "src-tauri" / "tauri.conf.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config["bundle"]["windows"] = {
        "webviewInstallMode": {"type": "fixedRuntime", "path": "webview-runtime"}
    }
    config_path.write_text(json.dumps(config), encoding="utf-8")
    write(root, "src-tauri/webview-runtime/msedgewebview2.exe", fake_pe(0x8664))
    write(root, "src-tauri/webview-runtime/msedge.dll", fake_pe(0x8664, dll=True))
    write(root, "src-tauri/webview-runtime/icudtl.dat", b"icu")
    write(root, "src-tauri/webview-runtime/resources.pak", b"resources")

    result = plan(root, tmp_path / "work")
    assert not result["issues"], result["issues"]
    assert result["rust_special"]["webview_install_mode"] == "fixedRuntime"
    assert result["rust_special"]["webview_fixed_runtime"]["file_count"] == 4


def test_native_tauri_fixed_webview_runtime_rejects_incomplete_payload(tmp_path):
    from tests.packaging.test_rust_extended_adapters import fake_pe

    root = project(tmp_path, "tauri-msi")
    config_path = root / "src-tauri" / "tauri.conf.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config["bundle"]["windows"] = {
        "webviewInstallMode": {"type": "fixedRuntime", "path": "webview-runtime"}
    }
    config_path.write_text(json.dumps(config), encoding="utf-8")
    write(root, "src-tauri/webview-runtime/msedgewebview2.exe", fake_pe(0x8664))

    result = plan(root, tmp_path / "work")
    assert result["issues"]
    assert any("fixedRuntime klasörü eksik" in message for message in result["issues"])
    assert result["steps"] == []


def test_native_tauri_toml_uses_documented_kebab_case_fields(tmp_path):
    root = project(tmp_path, "tauri-nsis")
    cfg = root / "src-tauri" / "tauri.conf.json"
    cfg.unlink()
    write(root, "src-tauri/Tauri.toml", '''product-name = "Demo"
version = "1.2.3"
identifier = "org.example.demo"
[build]
before-build-command = "npm run build"
frontend-dist = "../dist"
[bundle]
active = true
[ bundle.windows ]
webview-install-mode = { type = "downloadBootstrapper" }
''')
    cargo = root / "src-tauri" / "Cargo.toml"
    cargo_text = cargo.read_text(encoding="utf-8")
    cargo_text = cargo_text.replace('tauri="2"', 'tauri={version="2",features=["config-toml"]}')
    cargo_text += '\n[build-dependencies]\ntauri-build={version="2",features=["config-toml"]}\n'
    cargo.write_text(cargo_text, encoding="utf-8")
    setting(root, "tauri-nsis")

    result = plan(root, tmp_path / "work")
    assert not result["issues"], result["issues"]
    assert result["rust_special"]["webview_install_mode"] == "downloadBootstrapper"
    assert result["rust_frontend"] == "dist"
    assert result["steps"][:2] == [["npm.cmd", "ci"], ["npm.cmd", "run", "build"]]


def test_native_tauri_fixed_webview_runtime_rejects_mixed_pe_architectures(tmp_path):
    from tests.packaging.test_rust_extended_adapters import fake_pe

    root = project(tmp_path, "tauri-msi")
    config_path = root / "src-tauri" / "tauri.conf.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    config["bundle"]["windows"] = {
        "webviewInstallMode": {"type": "fixedRuntime", "path": "webview-runtime"}
    }
    config_path.write_text(json.dumps(config), encoding="utf-8")
    write(root, "src-tauri/webview-runtime/msedgewebview2.exe", fake_pe(0x8664))
    write(root, "src-tauri/webview-runtime/msedge.dll", fake_pe(0x14c, dll=True))
    write(root, "src-tauri/webview-runtime/icudtl.dat", b"icu")
    write(root, "src-tauri/webview-runtime/resources.pak", b"resources")

    result = plan(root, tmp_path / "work")
    assert result["issues"]
    assert any("mimarileri uyuşmuyor" in message for message in result["issues"])
    assert result["steps"] == []
