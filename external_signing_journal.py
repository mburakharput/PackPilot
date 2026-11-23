"""Numbered, evidenced stages for the imported-artifact LOCAL signature path.

These descriptions do not constitute build, test, Authenticode or publication
receipts. Only the signing worker can emit stage-start events; completion is
checked separately against the pinned artifact and detached signature.
"""

EXTERNAL_SIGN_STAGES = (
    'Dış paket dosyasını seç ve denetle',
    'Uygulama kimliğini doğrula',
    'Kayıtlı Ed25519 anahtarını doğrula',
    'Paket dosyasının SHA-256 bütünlüğünü doğrula',
    'Yerel Ed25519 imzasını oluştur',
    'Oluşturulan imzayı doğrula',
)


def stage_message(index):
    """Print-compatible event. Preserve titles verbatim in the compact view."""
    if not isinstance(index, int) or not 1 <= index <= len(EXTERNAL_SIGN_STAGES):
        raise ValueError('Geçersiz dış imzalama aşaması')
    return f'[{index}] {EXTERNAL_SIGN_STAGES[index - 1]}'


def completed_external_signature(pending, result, proof_verified):
    """Presentation gate only, never permission to publish."""
    return bool(result == 0 and isinstance(pending, dict)
                and pending.get('external') is True and proof_verified is True
                and pending.get('artifact') and pending.get('sha256') and pending.get('app'))
