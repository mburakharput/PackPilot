import hashlib
import json
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from legacy_updater_bridge import candidate
from secure_update import verify_manifest, load_policy


def fixture(tmp_path):
    private = Ed25519PrivateKey.generate()
    raw = private.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    name = 'trust.pub'
    (tmp_path / name).write_bytes(private.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
    policy = {'schema': 1, 'app': 'Package-Pilotage', 'repository': 'team/Original',
              'public_key': name, 'key_sha256': hashlib.sha256(raw).hexdigest()}
    (tmp_path / 'update-policy.json').write_text(json.dumps(policy), encoding='utf-8')
    setup = tmp_path / 'PackPilot-1.3.26-64bit.exe'
    setup.write_bytes(b'only a dummy test artifact')
    return tmp_path / 'update-policy.json', setup, private


def test_legacy_manifest_is_signed_with_existing_trust_and_bound_to_original_repo(tmp_path):
    policy_path, setup, private = fixture(tmp_path)
    result = candidate(setup, '1.3.26', policy_path, private)
    assert result['repository'] == 'team/Original'
    assert result['tag'] == 'Package-Pilotage-v1.3.26'
    assert result['manifest_name'] == 'Package-Pilotage-1.3.26-manifest.json'
    assert not result['authorized_to_publish']
    policy, public = load_policy(policy_path)
    assert verify_manifest(result['manifest'], result['signature'], policy, public, '1.3.24')['name'] == setup.name


def test_bridge_does_not_accept_changed_signing_key_or_new_name_policy(tmp_path):
    policy_path, setup, private = fixture(tmp_path)
    with pytest.raises(ValueError, match='güven köküyle'):
        candidate(setup, '1.3.26', policy_path, Ed25519PrivateKey.generate())
    policy = json.loads(policy_path.read_text(encoding='utf-8'))
    policy['app'] = 'PackPilot'
    policy_path.write_text(json.dumps(policy), encoding='utf-8')
    with pytest.raises(ValueError, match='Eski kurulumun'):
        candidate(setup, '1.3.26', policy_path, private)
