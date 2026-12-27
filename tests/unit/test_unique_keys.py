from pathlib import Path
import pytest
from signing_manager import generate_unique_key, key_status, SigningError, sign_artifact
from signature_verify import verify_release_artifact


def test_distinct_keys_and_signatures(tmp_path):
    config = tmp_path / 'settings.json'
    a = generate_unique_key(config, 'mediasist', tmp_path / 'MediAsist.key')
    b = generate_unique_key(config, 'mizansen', tmp_path / 'Mizansen.key')
    c = generate_unique_key(config, 'kanalizasyon', tmp_path / 'Kanalizasyon.key')
    assert len({a['fingerprint'], b['fingerprint'], c['fingerprint']}) == 3
    assert all(x['migration_required'] for x in (a,b,c))
    artifact = tmp_path / 'candidate.zip'
    artifact.write_bytes(b'example')
    signed = sign_artifact(config, 'mizansen', artifact)
    assert verify_release_artifact(artifact, signed['signature'], b['public_path'], signed['sha256'])['verified']


def test_no_overwrite_or_lost_key(tmp_path):
    config = tmp_path / 'settings.json'
    path = tmp_path / 'MediAsist.key'
    generate_unique_key(config, 'mediasist', path)
    before = path.read_bytes()
    with pytest.raises(SigningError, match='üzerine'):
        generate_unique_key(config, 'mizansen', path)
    assert path.read_bytes() == before
    assert key_status(config, 'mizansen') is None


def test_public_file_collision_does_not_create_private(tmp_path):
    public = tmp_path / 'Mizansen.pub.pem'
    public.write_text('existing')
    with pytest.raises(SigningError, match='üzerine'):
        generate_unique_key(tmp_path / 'settings.json', 'mizansen', tmp_path / 'Mizansen.key')
    assert not (tmp_path / 'Mizansen.key').exists()
    assert public.read_text() == 'existing'
