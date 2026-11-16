"""Application-agnostic on-demand Ed25519 enrollment acceptance tests."""
import json
import zipfile
from pathlib import Path

import pytest

from signing_onboarding import provision_missing_key
from signing_manager import SigningError
from source_signing_bridge import (signing_app_id, needs_public_key,
                                   bound_public_hex, bind_public_key)


def config_in(source, value=''):
    source.mkdir(parents=True, exist_ok=True)
    (source / 'release-config.json').write_text(json.dumps({
        'name': 'ArbitraryApp', 'signing_public_key': value}), encoding='utf-8')


def test_new_unregistered_source_is_identified_without_catalog(tmp_path):
    source = tmp_path / 'src'
    config_in(source)
    assert needs_public_key(source)
    assert signing_app_id('New App 2026') == 'New-App-2026'


def test_zip_source_detected_without_extracting_or_running(tmp_path):
    path = tmp_path / 'sample.zip'
    with zipfile.ZipFile(path, 'w') as f:
        f.writestr('source/release-config.json', json.dumps({'signing_public_key': ''}))
    assert needs_public_key(path)


def test_key_generated_once_and_only_public_key_in_staged_source(tmp_path):
    src = tmp_path / 'src'; config_in(src)
    signing_db = tmp_path / 'signing.json'
    record, created = provision_missing_key(signing_db, 'ArbitraryApp')
    assert created is True
    other, created = provision_missing_key(signing_db, 'ArbitraryApp')
    assert not created and other['fingerprint'] == record['fingerprint']
    assert bind_public_key(src, signing_db, 'ArbitraryApp') is True
    result = json.loads((src/'release-config.json').read_text())
    assert result['signing_public_key'] == bound_public_hex(signing_db, 'ArbitraryApp')
    assert len(result['signing_public_key']) == 64
    assert 'PRIVATE KEY' not in (src/'release-config.json').read_text()
    assert bind_public_key(src, signing_db, 'ArbitraryApp') is False


def test_no_key_does_not_create_one_silently(tmp_path):
    src = tmp_path/'src'; config_in(src)
    with pytest.raises(SigningError):
        bind_public_key(src, tmp_path/'missing.json', 'SomeApp')
    assert needs_public_key(src)


def test_existing_mismatched_public_key_cannot_be_overwritten(tmp_path):
    src = tmp_path/'src'; config_in(src, 'a'*64)
    db = tmp_path/'db.json'
    provision_missing_key(db, 'AnotherApp')
    with pytest.raises(SigningError, match='geçişi yasak'):
        bind_public_key(src, db, 'AnotherApp')
    assert json.loads((src/'release-config.json').read_text())['signing_public_key'] == 'a'*64


def test_invalid_key_identity_rejected(tmp_path):
    with pytest.raises(SigningError):
        signing_app_id('...')


def test_discovered_build_receives_only_public_key_from_enrolled_identity(tmp_path, monkeypatch):
    from source_windows_recipe import discover, build
    root = tmp_path / 'workspace'
    installer = root / 'installer'
    installer.mkdir(parents=True)
    (installer / 'build-windows.ps1').write_text('param()\n# signing_public_key\n')
    (installer / 'Other.iss').write_text(
        '[Setup]\nAppName=Other\nAppVersion=1.0.0\n'
        'OutputDir=..\\release\nOutputBaseFilename=Other-Setup\n')
    config_in(root)
    db = tmp_path / 'settings.json'
    provision_missing_key(db, 'Other')
    plan = discover(root)
    expected = root / plan['artifact']
    checked = []
    monkeypatch.setattr('build_receipt.verify_windows_pe', checked.append)

    def runner(command, cwd, **kwargs):
        value = json.loads((root / 'release-config.json').read_text())['signing_public_key']
        assert value == bound_public_hex(db, 'Other')
        assert 'PRIVATE KEY' not in (root / 'release-config.json').read_text()
        expected.parent.mkdir()
        expected.write_bytes(b'fake installer for mocked verifier')

    result = build(root, plan, {}, run=runner,
                   tools={'PowerShell': 'powershell.exe', 'Inno Setup': 'C:/Inno/ISCC.exe'},
                   signing_config=db, signing_app='Other')
    assert result == expected
    assert checked == [expected]
