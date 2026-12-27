"""Update metadata and nonblocking startup check regressions."""
import hashlib
import json
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from secure_update import check, verify_manifest, version_tuple


def publication(tmp_path, *, name='PackPilot-1.3.25-64bit.exe'):
    private = Ed25519PrivateKey.generate()
    public = private.public_key()
    key_bytes = public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    (tmp_path / 'signer.pub').write_bytes(public.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo))
    policy = {'schema': 1, 'app': 'Package-Pilotage', 'repository': 'team/Software-Releases',
              'public_key': 'signer.pub', 'key_sha256': hashlib.sha256(key_bytes).hexdigest()}
    (tmp_path / 'update-policy.json').write_text(json.dumps(policy))
    manifest = {'schema': 1, 'app': 'Package-Pilotage', 'version': '1.3.25',
                'tag': 'Package-Pilotage-v1.3.25', 'name': name,
                'size': 123, 'sha256': 'a' * 64}
    raw = json.dumps(manifest).encode()
    signature = private.sign(raw).hex().encode()
    release = {'tag_name': manifest['tag'], 'draft': False, 'prerelease': False,
               'assets': [{'name': asset} for asset in (
                   'Package-Pilotage-1.3.25-manifest.json',
                   'Package-Pilotage-1.3.25-manifest.json.sig', name)]}
    return tmp_path / 'update-policy.json', policy, private, raw, signature, release


def test_revision_only_allowed_on_installed_version():
    assert version_tuple('1.3.24-r267', installed=True) == (1, 3, 24, 0)
    for text in ('1.3.24-r267', '1.3.24-rc1', '1.3.24/evil'):
        with pytest.raises(ValueError):
            version_tuple(text)
    with pytest.raises(ValueError):
        version_tuple('1.3.24-r267/extra', installed=True)


def test_signed_filename_can_be_custom_and_must_match_single_release_asset(tmp_path):
    path, policy, key, raw, signature, release = publication(tmp_path, name='PackPilot-1.3.25-Custom.exe')
    checked = check(path, '1.3.24-r267',
                    run=lambda *args, **kwargs: SimpleNamespace(stdout=json.dumps([[release]])),
                    fetch=lambda url, limit: signature if url.endswith('.sig') else raw)
    assert checked['manifest']['name'] == 'PackPilot-1.3.25-Custom.exe'
    release['assets'].append({'name': 'PackPilot-1.3.25-Custom.exe'})
    with pytest.raises(ValueError, match='tekil'):
        check(path, '1.3.24-r267', run=lambda *a, **k: SimpleNamespace(stdout=json.dumps([[release]])),
              fetch=lambda url, limit: signature if url.endswith('.sig') else raw)


@pytest.mark.parametrize('filename', ['../evil.exe', 'dir/setup.exe', 'dir\\setup.exe',
                                     'https://evil/setup.exe', '..exe', 'a..b.exe',
                                     'a.exe?x=1', 'app.sh'])
def test_unsafe_signed_filename_rejected(tmp_path, filename):
    path, policy, private, raw, signature, release = publication(tmp_path, name=filename)
    with pytest.raises(ValueError):
        verify_manifest(raw, signature, policy, private.public_key(), '1.3.24-r267')


def test_signed_manifest_revision_not_accepted(tmp_path):
    path, policy, private, raw, signature, release = publication(tmp_path)
    data = json.loads(raw)
    data['version'] = '1.3.25-r4'
    raw = json.dumps(data).encode()
    signature = private.sign(raw).hex().encode()
    with pytest.raises(ValueError, match="Güncelleme sürümü geçersiz"):
        verify_manifest(raw, signature, policy, private.public_key(), '1.3.24-r267')


def test_read_only_startup_worker_never_blocks_close_inventory():
    from qt_close_state import active_close_blockers
    class Nonblocking:
        def isRunning(self):
            return False
    window = SimpleNamespace(app_update_panel=SimpleNamespace(worker=Nonblocking()))
    assert active_close_blockers(window) == []
