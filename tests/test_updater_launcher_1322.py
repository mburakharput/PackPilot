import hashlib
import json
from types import SimpleNamespace
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization
from cryptography.exceptions import InvalidSignature
from updater_launcher import helper_payload, launch, is_ready


@pytest.fixture
def helper(tmp_path):
    key = Ed25519PrivateKey.generate()
    public = key.public_key()
    (tmp_path / 'trusted.pub').write_bytes(public.public_bytes(serialization.Encoding.PEM,
                                                             serialization.PublicFormat.SubjectPublicKeyInfo))
    payload = bytearray(256)
    payload[:2] = b'MZ'
    payload[60:64] = (128).to_bytes(4, 'little')
    payload[128:132] = b'PE\x00\x00'
    executable = tmp_path / 'Package-Pilotage-Updater.exe'
    executable.write_bytes(payload)
    signature = executable.with_name(executable.name + '.sig')
    signature.write_bytes(key.sign(bytes(payload)))
    policy = {'schema': 1, 'app': 'Package-Pilotage', 'repository': 'owner/Software-Releases',
              'public_key': 'trusted.pub', 'key_sha256': hashlib.sha256(public.public_bytes(
                  serialization.Encoding.Raw, serialization.PublicFormat.Raw)).hexdigest(),
              'updater': {'name': executable.name, 'signature': signature.name,
                          'sha256': hashlib.sha256(payload).hexdigest()}}
    path = tmp_path / 'update-policy.json'
    path.write_text(json.dumps(policy))
    return SimpleNamespace(path=path, executable=executable, signature=signature,
                           policy=policy, payload=bytes(payload))


def test_helper_needs_pinned_hash_and_valid_independent_signature(helper, tmp_path):
    assert helper_payload(helper.path, tmp_path)[1] == helper.payload
    helper.signature.write_bytes(b'x' * 64)
    with pytest.raises(InvalidSignature):
        helper_payload(helper.path, tmp_path)


def test_changed_helper_is_not_launched(helper, tmp_path):
    helper.executable.write_bytes(helper.payload + b'tamper')
    with pytest.raises(ValueError, match='SHA-256'):
        helper_payload(helper.path, tmp_path)


def test_install_requires_new_explicit_approval(helper, tmp_path):
    with pytest.raises(ValueError, match='açık onay'):
        launch(helper.path, '1.0.0', tmp_path, tmp_path)


def test_readiness_is_bound_to_this_parent_and_nonce(tmp_path):
    path = tmp_path / 'ready.json'
    pending = {'ready_file': path, 'token': 'expected', 'parent_pid': 123,
               'process': SimpleNamespace(poll=lambda: None)}
    assert is_ready(pending) is False
    path.write_text(json.dumps({'schema': 1, 'token': 'other', 'parent_pid': 123}))
    with pytest.raises(ValueError, match='uyuşmuyor'):
        is_ready(pending)
    path.write_text(json.dumps({'schema': 1, 'token': 'expected', 'parent_pid': 123}))
    assert is_ready(pending) is True
    pending['process'] = SimpleNamespace(poll=lambda: 1)
    assert is_ready(pending) is False
