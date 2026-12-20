"""Conservative, display-only interpretation of local operation output.

Do not fabricate percentages: build tools do not expose a shared progress metric.
"""

def stage_from_line(message: str) -> str | None:
    text = message.casefold()
    if not text.strip():
        return None
    if 'job_created=' in text or 'kaynak' in text and ('indir' in text or 'çek' in text):
        return 'Kaynaklar hazırlanıyor'
    if 'pytest' in text or 'tests passed' in text or 'testler' in text:
        return 'Test çıktıları alınıyor'
    if 'pyinstaller' in text or 'building exe' in text:
        return 'Uygulama derleniyor'
    if 'inno setup' in text or 'iscc.exe' in text or 'successful compile' in text:
        return 'Kurulum paketi derleniyor'
    if 'sha-256' in text or 'sha256' in text or 'doğrula' in text:
        return 'Paket doğrulanıyor'
    return None
