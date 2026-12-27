import json
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from release_signing_continuity import verify_previous


@pytest.mark.parametrize('scenario', ['valid', 'wrong-key', 'missing', 'different-setup'])
def test_previous_release_requires_same_key_and_bound_setup(tmp_path, monkeypatch, scenario):
    monkeypatch.setattr('release_version_guard.version_from_tag', lambda _, tag: tag.removeprefix('Demo-v'))
    monkeypatch.setattr('release_version_guard.layout', lambda *_: type('Target', (), {'release_repository': 'owner/releases'})())
    private = Ed25519PrivateKey.generate()
    trusted = Ed25519PrivateKey.generate() if scenario == 'wrong-key' else private
    public = tmp_path / 'publisher.pem'
    public.write_bytes(trusted.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
    setup = 'Demo-1.0.0-Setup-x64.exe'
    manifest = 'Demo-1.0.0-manifest.json'
    payload = json.dumps({'schema': 1, 'app': 'Demo', 'version': '1.0.0', 'tag': 'Demo-v1.0.0',
                          'name': setup, 'size': 123, 'sha256': 'a' * 64}).encode()
    signature = private.sign(payload).hex().encode() + b'\n'
    assets = [{'name': setup, 'size': 124 if scenario == 'different-setup' else 123, 'digest': 'sha256:' + 'a' * 64},
              {'name': manifest, 'size': len(payload)}, {'name': manifest + '.sig', 'size': len(signature)}]

    def api(*args):
        if args[0] == 'api':
            return json.dumps([[{'tag_name': 'Demo-v1.0.0', 'draft': scenario == 'missing',
                                 'prerelease': False, 'assets': assets}]])
        assert args[:5] == ('release', 'download', 'Demo-v1.0.0', '--repo', 'owner/releases')
        destination = Path(args[-1])
        (destination / manifest).write_bytes(payload)
        (destination / (manifest + '.sig')).write_bytes(signature)

    data = {'app': 'demo', 'repository': 'owner/releases', 'version': '1.0.1'}
    options = dict(manifest_app='Demo', manifest_pattern='Demo-{version}-manifest.json', api=api)
    if scenario == 'valid':
        assert verify_previous(data, public, **options) == 'Demo-v1.0.0'
    else:
        with pytest.raises(ValueError):
            verify_previous(data, public, **options)
