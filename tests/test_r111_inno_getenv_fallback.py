"""General Inno ISPP GetEnv fallback discovery, no Kapcatch-name special case."""
import os
from pathlib import Path
import pytest
from source_windows_recipe import discover, build


def _source(tmp_path):
    root = tmp_path / 'installer'
    root.mkdir()
    (root / 'build-windows.ps1').write_text('Write-Output "build"', encoding='utf-8')
    (root / 'Example.iss').write_text('''#define MyAppName "Any Product"
#define MyAppVersion GetEnv("APP_RELEASE_VERSION")
#if MyAppVersion == ""
  #define MyAppVersion "1.2.3"
#endif
#define MyOutput GetEnv("APP_SETUP_BASENAME")
#if MyOutput == ""
  #define MyOutput "Any-Setup-1.2.3"
#endif
#if !FileExists("..\\built\\program.exe")
 #error "build required"
#endif
[Setup]
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppId={{7B3EA4F8-B6B6-45D5-AB29-9DE4F1E26518}
OutputDir=..\\release
OutputBaseFilename={#MyOutput}
''', encoding='utf-8')
    return tmp_path


def test_fallbacks_resolve_without_executing_ispp(tmp_path, monkeypatch):
    monkeypatch.delenv('APP_RELEASE_VERSION', raising=False)
    monkeypatch.delenv('APP_SETUP_BASENAME', raising=False)
    plan = discover(_source(tmp_path))
    assert plan['version'] == '1.2.3'
    assert plan['artifact'] == 'release/Any-Setup-1.2.3.exe'
    assert plan['app_id'] == '7B3EA4F8-B6B6-45D5-AB29-9DE4F1E26518'


def test_environment_values_select_exact_runtime_setup(tmp_path, monkeypatch):
    monkeypatch.setenv('APP_RELEASE_VERSION', '2.0.0')
    monkeypatch.setenv('APP_SETUP_BASENAME', 'Any-Setup-2.0.0')
    plan = discover(_source(tmp_path))
    assert plan['version'] == '2.0.0'
    assert plan['artifact'] == 'release/Any-Setup-2.0.0.exe'
    monkeypatch.setattr('build_receipt.verify_windows_pe', lambda p: None)
    with pytest.raises(ValueError, match='ortam değişkeni'):
        build(tmp_path, plan, {}, run=lambda *a, **kw: (_ for _ in ()).throw(AssertionError('executed')),
              tools={'PowerShell': 'powershell.exe', 'Inno Setup': 'C:/ISCC.exe'})


def test_dangerous_environment_filename_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv('APP_SETUP_BASENAME', '..\\outside')
    with pytest.raises(ValueError, match='güvenli bir dosya adı'):
        discover(_source(tmp_path))
