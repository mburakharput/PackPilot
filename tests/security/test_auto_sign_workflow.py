import json
from pathlib import Path
from types import SimpleNamespace
import pytest
from workflow import execute, eligible_test_artifact
from signing_manager import SigningError


def test_windows_auto_sign_refused_before_running(tmp_path):
    calls = []
    with pytest.raises(SigningError, match='yalnızca doğrulanmış'):
        execute('rundows', tmp_path, runner=lambda *a, **k: calls.append(a), sign_test=True, signing_config=tmp_path/'keys.json')
    assert calls == []


def test_no_registered_key_refused(tmp_path):
    with pytest.raises(SigningError, match='tanıtılmamış'):
        execute('izrota', tmp_path, sign_test=True, signing_config=tmp_path/'keys.json')


def test_manifest_output_is_deterministic(tmp_path):
    (tmp_path/'manifest.json').write_text(json.dumps({'version': '2.3.6'}))
    assert eligible_test_artifact('izrota',tmp_path).name == 'Izrota-2.3.6-Chrome-Edge-TEST.zip'
    assert eligible_test_artifact('e-okul-yardimcisi',tmp_path).name == 'E-Okul-Yardimcisi-2.3.6-Chrome-Edge-TEST.zip'


def test_invalid_manifest_version_refused(tmp_path):
    (tmp_path/'manifest.json').write_text(json.dumps({'version': '../oops'}))
    with pytest.raises(SigningError, match='Geçersiz'):
        eligible_test_artifact('izrota',tmp_path)


def test_retired_extension_cannot_reach_signing_or_packaging(tmp_path):
    """A retired catalog ID cannot reach the legacy runner or create a signature.

    Valid registered packages use the managed schema=2 signing tests instead.
    """
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization
    from signing_manager import enroll_key, inspect_key
    key = tmp_path / 'key.pem'
    private = Ed25519PrivateKey.generate()
    key.write_bytes(private.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    cfg = tmp_path / 'keys.json'
    enroll_key(cfg, 'izrota', key, inspect_key(key)['fingerprint'])
    called = []
    with pytest.raises(ValueError, match='Bilinmeyen uygulama'):
        execute('izrota', tmp_path,
                runner=lambda *a, **k: called.append(a) or SimpleNamespace(returncode=1),
                sign_test=True, signing_config=cfg, emit=lambda _: None)
    assert called == []
    assert list(tmp_path.glob('*.sig')) == []
