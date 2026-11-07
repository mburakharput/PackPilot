import json
import pytest
from signing_onboarding import provision_missing_key
from signing_manager import SigningError, sign_artifact


def test_first_use_registers_and_signs(tmp_path):
    cfg = tmp_path / 'settings.json'
    rec, created = provision_missing_key(cfg, 'new-app')
    assert created and len(rec['fingerprint']) == 64
    assert rec['migration_required'] is True
    pkg = tmp_path / 'release.exe'
    pkg.write_bytes(b'payload')
    assert sign_artifact(cfg, 'new-app', pkg)['fingerprint'] == rec['fingerprint']
    again, created = provision_missing_key(cfg, 'new-app')
    assert not created and again['fingerprint'] == rec['fingerprint']


def test_broken_existing_key_never_rotated(tmp_path):
    cfg = tmp_path / 'settings.json'
    rec, _ = provision_missing_key(cfg, 'existing')
    from pathlib import Path
    Path(rec['path']).unlink()
    with pytest.raises(SigningError, match='otomatik değiştirme'):
        provision_missing_key(cfg, 'existing')
    assert json.loads(cfg.read_text())['keys']['existing']['fingerprint'] == rec['fingerprint']


def test_orphan_key_never_overwritten(tmp_path):
    cfg = tmp_path / 'settings.json'
    d = tmp_path / 'keys'
    d.mkdir()
    (d / 'new-app.key').write_text('orphan')
    with pytest.raises(SigningError, match='üzerine yazılmadı'):
        provision_missing_key(cfg, 'new-app', key_directory=d)
    assert (d / 'new-app.key').read_text() == 'orphan'


def test_other_application_isolated(tmp_path):
    cfg = tmp_path / 'settings.json'
    first, _ = provision_missing_key(cfg, 'first')
    second, _ = provision_missing_key(cfg, 'second')
    assert first['fingerprint'] != second['fingerprint']
    assert provision_missing_key(cfg, 'first')[0]['fingerprint'] == first['fingerprint']


def test_invalid_app_names_rejected(tmp_path):
    for app in ('../bad', 'bad/path', '', 'a' * 90):
        with pytest.raises(SigningError):
            provision_missing_key(tmp_path / 'c.json', app)
