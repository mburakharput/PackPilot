from pathlib import Path
import json
import pytest
from signing_onboarding import provision_missing_key
from signing_manager import SigningError, key_status, sign_artifact
from signing_key_directory import centralize_keys, key_directory


def test_migrate_two_and_new_keys_use_shared_folder(tmp_path):
    config = tmp_path / 'registry.json'
    a, _ = provision_missing_key(config, 'alpha')
    b, _ = provision_missing_key(config, 'beta')
    moved = centralize_keys(config, tmp_path / 'Desktop' / 'Imza Anahtarlari')
    assert moved['moved'] == 2 and moved['remnants'] == []
    for app, old in [('alpha', a), ('beta', b)]:
        now = key_status(config, app)
        assert now['fingerprint'] == old['fingerprint']
        assert Path(now['path']).parent == key_directory(config)
        assert not Path(old['path']).exists()
    c, created = provision_missing_key(config, 'gamma')
    assert created and Path(c['path']).parent == key_directory(config)
    pkg = tmp_path / 'package.exe'
    pkg.write_bytes(b'valid')
    assert sign_artifact(config, 'alpha', pkg)['fingerprint'] == a['fingerprint']


def test_existing_destination_never_overwritten_and_no_registry_change(tmp_path):
    config = tmp_path / 'registry.json'
    original, _ = provision_missing_key(config, 'app')
    destination = tmp_path / 'common'
    destination.mkdir()
    collision = destination / 'app.key'
    collision.write_bytes(b'different secret')
    before = config.read_bytes()
    with pytest.raises(SigningError, match='üzerine yazılmadı'):
        centralize_keys(config, destination)
    assert config.read_bytes() == before
    assert Path(original['path']).exists()
    assert collision.read_bytes() == b'different secret'


def test_missing_registered_key_fails_closed(tmp_path):
    config = tmp_path / 'registry.json'
    original, _ = provision_missing_key(config, 'app')
    Path(original['path']).unlink()
    with pytest.raises(SigningError, match='eski anahtar eksik'):
        centralize_keys(config, tmp_path / 'common')
    assert key_status(config, 'app')['path'] == original['path']


def test_second_app_collision_rolls_back_prepared_first(tmp_path):
    config = tmp_path / 'registry.json'
    provision_missing_key(config, 'alpha')
    provision_missing_key(config, 'beta')
    target = tmp_path / 'common'
    target.mkdir()
    (target / 'beta.key').write_bytes(b'occupied')
    before = config.read_bytes()
    with pytest.raises(SigningError):
        centralize_keys(config, target)
    assert config.read_bytes() == before
    assert not (target / 'alpha.key').exists()
    assert not (target / 'alpha.pub.pem').exists()


def test_directory_setting_with_zero_keys(tmp_path):
    config = tmp_path / 'registry.json'
    chosen = tmp_path / 'chosen'
    result = centralize_keys(config, chosen)
    assert result['moved'] == 0
    assert key_directory(config) == chosen
    new, _ = provision_missing_key(config, 'first')
    assert Path(new['path']).parent == chosen
