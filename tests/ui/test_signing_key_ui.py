from tests.helpers.paths import contract_anchor
from ui_contract_sources import read_window_sources
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = read_window_sources(contract_anchor(__file__))
CONTROLS_SOURCE = (ROOT / 'src/ui/source_tool_controls.py').read_text(encoding='utf-8')


def test_full_fingerprint_visible_and_readonly():
    assert "self.signing_fingerprint.setReadOnly(True)" in CONTROLS_SOURCE
    assert "self.signing_fingerprint.setText(record['fingerprint'])" in SOURCE


def test_key_actions_available():
    for method in ('_copy_signing_fingerprint', '_verify_registered_key', '_export_public_key'):
        assert f'def {method}(self):' in SOURCE
    assert "QApplication.clipboard().setText(info['fingerprint'])" in SOURCE


def test_export_only_public_key_and_refuse_overwrite():
    assert "stream.write(info['public_pem'])" in SOURCE
    assert "target.open('xb')" in SOURCE
    assert 'key = verified_signing_key(SIGNING_SETTINGS, app)' in SOURCE
    verifier = Path(__file__).resolve().parents[2] / 'src/release/universal_existing_package_review.py'
    assert "actual != record.get('fingerprint')" in verifier.read_text(encoding='utf-8')


def test_key_change_confirmation_and_no_delete():
    assert "existing['fingerprint'] != info['fingerprint']" in SOURCE
    assert "'Anahtar değiştirme onayı'" in SOURCE
    assert "Eski özel anahtar dosyası silinmeyecek" in SOURCE
