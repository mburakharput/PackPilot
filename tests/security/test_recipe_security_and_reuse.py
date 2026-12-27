import json

import pytest

from owned_workspace import _is_public_certificate_bundle, cleanup, register
from source_windows_recipe import build, discover


def test_public_certificate_bundle_is_not_private_key(tmp_path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from cryptography.x509.oid import NameOID
    from datetime import datetime, timedelta, timezone

    key = ed25519.Ed25519PrivateKey.generate()
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Test CA')])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(15)
            .not_valid_before(datetime.now(timezone.utc) - timedelta(days=1))
            .not_valid_after(datetime.now(timezone.utc) + timedelta(days=1))
            .sign(key, None))
    pem = cert.public_bytes(serialization.Encoding.PEM)
    root = tmp_path / 'working'
    root.mkdir()
    owner = register(root)
    folder = root / 'python' / 'site-packages' / 'certifi'
    folder.mkdir(parents=True)
    (folder / 'cacert.pem').write_bytes(pem * 3)
    assert _is_public_certificate_bundle(folder / 'cacert.pem')
    cleanup(root, tmp_path, owner)
    assert not root.exists()

    private_path = tmp_path / 'private.pem'
    private_path.write_bytes(key.private_bytes(serialization.Encoding.PEM,
                             serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    assert not _is_public_certificate_bundle(private_path)
    private_path.write_bytes(pem + key.private_bytes(serialization.Encoding.PEM,
                             serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    assert not _is_public_certificate_bundle(private_path)


def _project(tmp_path, script):
    installer = tmp_path / 'installer'
    installer.mkdir()
    (installer / 'build-windows.ps1').write_text(script, encoding='utf-8')
    (installer / 'App.iss').write_text(
        '[Setup]\nAppName=App\nAppVersion=1.0.0\nAppPublisher=Company\n'
        'OutputDir=..\\release\nOutputBaseFilename=App-Setup\n', encoding='utf-8')
    return discover(tmp_path)


def test_preverified_source_passes_skip_tests_if_explicit_switch(tmp_path, monkeypatch):
    plan = _project(tmp_path, 'param(\n    [switch]$SkipTests\n)\n')
    calls = []
    monkeypatch.setattr('build_receipt.verify_windows_pe', lambda _: None)

    def run(cmd, cwd, **kwargs):
        calls.append(cmd)
        path = tmp_path / plan['artifact']
        path.parent.mkdir()
        path.write_bytes(b'PE test stub')

    build(tmp_path, plan, {}, run=run,
          tools={'PowerShell': 'powershell.exe', 'Inno Setup': 'C:/Inno/ISCC.exe'},
          preverified_tests=True)
    assert calls[0][-1] == '-SkipTests'


def test_unknown_script_does_not_receive_unrecognized_switch(tmp_path, monkeypatch):
    plan = _project(tmp_path, 'Write-Output "build"\n')
    calls = []
    monkeypatch.setattr('build_receipt.verify_windows_pe', lambda _: None)

    def run(cmd, cwd, **kwargs):
        calls.append(cmd)
        path = tmp_path / plan['artifact']
        path.parent.mkdir()
        path.write_bytes(b'PE test stub')

    build(tmp_path, plan, {}, run=run,
          tools={'PowerShell': 'powershell.exe', 'Inno Setup': 'C:/Inno/ISCC.exe'},
          preverified_tests=True)
    assert '-SkipTests' not in calls[0]


def test_unset_release_signing_key_blocks_before_build(tmp_path):
    plan = _project(tmp_path, '# Ed25519 signing_public_key enforced\n')
    (tmp_path / 'release-config.json').write_text(json.dumps({'signing_public_key': ''}))
    with pytest.raises(ValueError, match='Ed25519 açık anahtarı'):
        build(tmp_path, plan, {}, run=lambda *a, **kw: pytest.fail('build started'),
              tools={'PowerShell': 'powershell.exe', 'Inno Setup': 'C:/Inno/ISCC.exe'})
