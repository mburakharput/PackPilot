import hashlib
import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from signing_manager import enroll_key, fingerprint
from universal_existing_package_review import inspect_existing


@pytest.mark.parametrize('app,version,prefix', [
    ('ornek-python', '2.3.1', 'OrnekPython'),
    ('ornek-electron', '5.6.0', 'OrnekElectron'),
    ('ornek-dotnet', '3.2.4', 'OrnekDotnet'),
])
def test_universal_profile_signed_sidecars_read_only(tmp_path, app, version, prefix):
    private = Ed25519PrivateKey.generate()
    raw = private.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                serialization.NoEncryption())
    private_path = tmp_path / f'{app}.key'
    private_path.write_text(raw.hex())
    conf = tmp_path / 'signing.json'
    pin = fingerprint(private)
    enroll_key(conf, app, private_path, pin)
    exe = tmp_path / f'{prefix}-{version}-Setup-x64.exe'
    exe.write_bytes(b'MZ' + app.encode())
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    manifest = tmp_path / f'{prefix}-{version}-manifest.json'
    content = json.dumps({'name': exe.name, 'version': version, 'size': exe.stat().st_size,
                          'sha256': digest, 'tag': f'{prefix}-v{version}'}).encode()
    manifest.write_bytes(content)
    (tmp_path / (manifest.name + '.sig')).write_text(private.sign(content).hex())
    (tmp_path / (exe.name + '.sha256')).write_text(f'{digest}  {exe.name}\n')
    profile = {'schema': 1, 'applications': {app: {'trusted_fingerprint': pin,
               'manifest_name_pattern': f'{prefix}-{{version}}-manifest.json',
               'release_tag': f'{prefix}-v{{version}}'}}}
    def package_reader(_):
        return {'app': app, 'version': version, 'artifact': exe, 'sha256': digest, 'tested': True}
    report = inspect_existing(app, exe, conf, trust_profile=profile, package_reader=package_reader)
    assert report['local_manifest_signature_verified'] is True
    assert report['release_eligible'] is False
    assert report['installed_updater_trust_proven'] is False
    assert not list(tmp_path.glob('job-*'))
    manifest.write_bytes(content + b' ')
    invalid = inspect_existing(app, exe, conf, trust_profile=profile, package_reader=package_reader)
    assert not invalid['local_manifest_signature_verified']
    assert not invalid['release_eligible']


def test_wrong_app_and_unpinned_key_rejected(tmp_path):
    exe = tmp_path / 'a.exe'
    exe.write_bytes(b'MZ')
    package = lambda _: {'app': 'foo', 'version': '1.0.0', 'artifact': exe, 'sha256': hashlib.sha256(exe.read_bytes()).hexdigest()}
    with pytest.raises(ValueError, match='uygulamayla'):
        inspect_existing('bar', exe, tmp_path / 'x', trust_profile={'schema': 1}, package_reader=package)
    with pytest.raises(ValueError, match='parmak izi tanımlı değil'):
        inspect_existing('foo', exe, tmp_path / 'x', trust_profile={'schema': 1, 'applications': {}}, package_reader=package)
