import hashlib
import json
from types import SimpleNamespace

import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import secure_update as update


@pytest.fixture
def bundle(tmp_path):
    key = Ed25519PrivateKey.generate()
    public = key.public_key()
    (tmp_path / 'publisher.pem').write_bytes(public.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    raw_key = public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    policy = {'schema': 1, 'app': 'Package-Pilotage', 'repository': 'owner/Software-Releases',
              'public_key': 'publisher.pem', 'key_sha256': hashlib.sha256(raw_key).hexdigest()}
    path = tmp_path / 'update-policy.json'
    path.write_text(json.dumps(policy))
    from tests.fixtures.pe_structure_fixture import structured_pe
    payload = structured_pe()  # structural fixture, never executed
    data = {'schema': 1, 'app': 'Package-Pilotage', 'version': '1.3.20',
            'tag': 'Package-Pilotage-v1.3.20', 'name': 'PackPilot-1.3.20-64bit.exe',
            'size': len(payload), 'sha256': hashlib.sha256(payload).hexdigest()}
    raw = json.dumps(data).encode()
    return SimpleNamespace(key=key, policy=policy, path=path, data=data, raw=raw,
                           signature=key.sign(raw).hex().encode(), payload=payload)


def test_signed_download_and_independent_recheck(bundle, tmp_path):
    candidate = {'raw': bundle.raw, 'signature': bundle.signature}
    directory = update.stage(bundle.path, '1.3.19', tmp_path / 'downloads', candidate,
                             fetch=lambda url, limit: bundle.payload)
    artifact = update.verify_staged(bundle.path, '1.3.19', directory)
    assert artifact.read_bytes() == bundle.payload
    artifact.write_bytes(b'tampered')
    with pytest.raises(ValueError):
        update.verify_staged(bundle.path, '1.3.19', directory)


@pytest.mark.parametrize('field,value', [
    ('app', 'Other-App'), ('tag', 'Other-v1.3.20'), ('name', '../run.exe'),
    ('schema', True), ('size', True), ('size', 0), ('sha256', '0'),
    ('version', '1.3.18'), ('version', '1.3.19'), ('version', '1.3.19.0')])
def test_signed_but_wrong_manifest_is_rejected(bundle, field, value):
    data = {**bundle.data, field: value}
    raw = json.dumps(data).encode()
    with pytest.raises(ValueError):
        update.verify_manifest(raw, bundle.key.sign(raw).hex().encode(),
                               bundle.policy, bundle.key.public_key(), '1.3.19')


def test_wrong_signature_and_rotated_untrusted_key_rejected(bundle):
    with pytest.raises(InvalidSignature):
        update.verify_manifest(bundle.raw + b' ', bundle.signature,
                               bundle.policy, bundle.key.public_key(), '1.3.19')
    other = Ed25519PrivateKey.generate().public_key()
    (bundle.path.parent / 'publisher.pem').write_bytes(other.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    with pytest.raises(ValueError, match='parmak izi'):
        update.load_policy(bundle.path)


def test_wrong_download_never_creates_stage(bundle, tmp_path):
    with pytest.raises(ValueError, match='SHA-256'):
        update.stage(bundle.path, '1.3.19', tmp_path / 'downloads',
                     {'raw': bundle.raw, 'signature': bundle.signature},
                     fetch=lambda url, limit: b'wrong')
    assert not (tmp_path / 'downloads').exists()


def release(bundle, **overrides):
    return {'tag_name': bundle.data['tag'], 'draft': False, 'prerelease': False,
            'assets': [{'name': bundle.data['name']},
                       {'name': 'Package-Pilotage-1.3.20-manifest.json'},
                       {'name': 'Package-Pilotage-1.3.20-manifest.json.sig'}], **overrides}


@pytest.mark.parametrize('flags', [{'draft': True}, {'prerelease': True}, {'draft': None}])
def test_no_draft_or_prerelease_is_an_update(bundle, flags):
    def no_fetch(*args):
        raise AssertionError('draft must not download')
    assert update.check(bundle.path, '1.3.19', run=lambda *a, **k:
        SimpleNamespace(stdout=json.dumps([[release(bundle, **flags)]])), fetch=no_fetch) is None


def test_check_binds_published_tag_to_signature(bundle, monkeypatch):
    urls = []
    from unittest.mock import Mock
    monkeypatch.setattr(update.subprocess, 'CREATE_NO_WINDOW', 0x08000000, raising=False)
    def fetch(url, limit):
        urls.append(url)
        return bundle.signature if url.endswith('.sig') else bundle.raw
    run = Mock(return_value=SimpleNamespace(stdout=json.dumps([[release(bundle)]])))
    checked = update.check(bundle.path, '1.3.19', run=run, fetch=fetch)
    assert run.call_args.kwargs['creationflags'] == 0x08000000
    assert checked['manifest'] == bundle.data
    assert all(url.startswith('https://github.com/owner/Software-Releases/releases/download/') for url in urls)


@pytest.mark.parametrize('url', ['http://github.com/a', 'https://evil.example/a',
    'https://github.com.evil.example/a', 'file:///C:/run.exe', 'https://name@github.com/a'])
def test_untrusted_download_url_rejected(url):
    with pytest.raises(ValueError):
        update.download(url, 100)


def test_helper_requires_separate_install_approval():
    from independent_updater import install
    with pytest.raises(ValueError, match='açık onay'):
        install('untrusted', 1)


def test_windows_helper_waits_rechecks_and_locks_launch_path(bundle, tmp_path, monkeypatch):
    import os
    import subprocess
    import sys
    import independent_updater as helper
    if os.name != 'nt':
        pytest.skip('Windows handle locks require Windows')
    (tmp_path / 'VERSION.txt').write_text('1.3.19')
    monkeypatch.setattr(helper, '__file__', str(tmp_path / 'src/release/independent_updater.py'))
    directory = update.stage(bundle.path, '1.3.19', tmp_path / 'downloads',
        {'raw': bundle.raw, 'signature': bundle.signature}, fetch=lambda *a: bundle.payload)
    parent = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(.5)'],
                              creationflags=0x08000000)
    calls = []
    def simulated_installer(command, **kwargs):
        # Real Windows locks, synthetic signed bytes; no actual installer executes.
        assert parent.poll() is not None
        with pytest.raises(OSError):
            Path(command[0]).write_bytes(b'tampered')
        with pytest.raises(OSError):
            directory.rename(directory.with_name('replaced'))
        calls.append(command)
        return SimpleNamespace(returncode=0)
    from pathlib import Path
    monkeypatch.setattr(helper.subprocess, 'run', simulated_installer)
    try:
        helper.install(directory, parent.pid, approved=True)
    finally:
        parent.wait(timeout=5)
    assert len(calls) == 1

def test_standard_setup_requires_separate_approval(bundle, tmp_path):
    with pytest.raises(ValueError, match='açık onay'):
        update.launch_setup(bundle.path, '1.3.19', tmp_path)


def test_tampered_standard_setup_never_creates_process(bundle, tmp_path, monkeypatch):
    import os
    if os.name != 'nt':
        pytest.skip('Standard Setup launch is Windows only')
    directory = update.stage(bundle.path, '1.3.19', tmp_path / 'downloads',
        {'raw': bundle.raw, 'signature': bundle.signature}, fetch=lambda *args: bundle.payload)
    (directory / bundle.data['name']).write_bytes(b'tampered')
    calls = []
    monkeypatch.setattr(update.subprocess, 'Popen', lambda *args, **kwargs: calls.append(args))
    with pytest.raises(ValueError):
        update.launch_setup(bundle.path, '1.3.19', directory, approved=True)
    assert calls == []
