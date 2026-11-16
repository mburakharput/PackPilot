"""r116 general source-only Git archive and post-Setup status contracts."""
import subprocess
import zipfile
from pathlib import Path

import pytest

from owned_workspace import _is_public_certificate_bundle, cleanup, register
from source_windows_recipe import build, discover


def project(tmp_path, script):
    folder = tmp_path / 'installer'
    folder.mkdir()
    (folder / 'build-windows.ps1').write_text(script, encoding='utf-8')
    (folder / 'Generic.iss').write_text('[Setup]\nAppName=Generic\nAppPublisher=Publisher\n'
                                        'AppVersion=3.0.0\nOutputDir=..\\release\n'
                                        'OutputBaseFilename=Generic-Setup\n')
    (tmp_path / 'readme.md').write_text('SOURCE ONLY CONTENT')
    return discover(tmp_path)


def test_source_only_git_archive_uses_explicit_ephemeral_snapshot(tmp_path, monkeypatch):
    if not __import__('shutil').which('git'):
        pytest.skip('Git not installed')
    plan = project(tmp_path, 'git archive --format=zip HEAD -o source.zip\n')
    monkeypatch.setattr('build_receipt.verify_windows_pe', lambda _: None)
    expected = tmp_path / plan['artifact']

    def run(cmd, cwd, **kwargs):
        assert (cwd / '.git').is_dir()
        subprocess.run(['git', 'archive', '--format=zip', 'HEAD', '-o', 'source.zip'],
                       cwd=cwd, check=True, capture_output=True)
        with zipfile.ZipFile(cwd / 'source.zip') as archive:
            assert archive.read('readme.md') == b'SOURCE ONLY CONTENT'
            assert '.git/config' not in archive.namelist()
        expected.parent.mkdir()
        expected.write_bytes(b'test EXE')

    assert build(tmp_path, plan, {}, run=run,
                 tools={'PowerShell': 'powershell.exe', 'Inno Setup': '/inno/ISCC.exe'}) == expected


def test_post_build_failure_does_not_hide_valid_installer(tmp_path, monkeypatch, capsys):
    plan = project(tmp_path, 'Write-Output Build\n')
    monkeypatch.setattr('build_receipt.verify_windows_pe', lambda _: None)
    def run(cmd, cwd, **kwargs):
        target = tmp_path / plan['artifact']
        target.parent.mkdir()
        target.write_bytes(b'test EXE')
        raise subprocess.CalledProcessError(1, cmd)
    with pytest.raises(subprocess.CalledProcessError):
        build(tmp_path, plan, {}, run=run,
              tools={'PowerShell': 'powershell.exe', 'Inno Setup': '/inno/ISCC.exe'})
    output = capsys.readouterr().out
    assert 'SOURCE_RECIPE_SETUP_BUILT=' in output
    assert 'SOURCE_RECIPE_POSTBUILD_FAILED=' in output


def test_comment_laden_certificate_bundle_is_public_not_secret(tmp_path):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from cryptography.x509.oid import NameOID
    from datetime import datetime, timedelta, timezone
    key = ed25519.Ed25519PrivateKey.generate()
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Fake CA')])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(7)
            .not_valid_before(datetime.now(timezone.utc) - timedelta(days=1))
            .not_valid_after(datetime.now(timezone.utc) + timedelta(days=1))
            .sign(key, None))
    pem = cert.public_bytes(serialization.Encoding.PEM)
    root = tmp_path / 'temp'
    root.mkdir()
    owner = register(root)
    bundle = root / 'cacert.pem'
    bundle.write_bytes(b'# Public CA roots\n# Provided by certifi\n\n' + pem + b'\n# comments between roots\n' + pem)
    assert _is_public_certificate_bundle(bundle)
    cleanup(root, tmp_path, owner)
    assert not root.exists()
    not_public = tmp_path / 'bad.pem'
    not_public.write_bytes(b'# this is not only a cert\n' + pem + key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()))
    assert not _is_public_certificate_bundle(not_public)
