"""Missing trusted key must be actionable without weakening verification."""
import pytest
import automatic_signing
from signing_manager import SigningError

def test_unpinned_app_reports_actionable_guidance_and_keeps_blocked():
    with pytest.raises(SigningError) as exc:
        automatic_signing.trusted_updater_public_pem('unknown-app-r74')
    message = str(exc.value)
    assert 'güvenilir açık anahtar tanımlı veya doğrulanmış değil' in message
    assert 'Anahtarı tanıt / değiştir' in message
    assert 'yayın yapılmadı' in message
    assert 'otomatik kurmaz' in message

def test_known_pinned_key_still_exports_public_pem():
    pem = automatic_signing.trusted_updater_public_pem('rundows')
    assert pem.startswith(b'-----BEGIN PUBLIC KEY-----')
