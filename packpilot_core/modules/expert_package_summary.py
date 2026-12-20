"""Evidence-safe, read-only summary for Expert Mode package preparation."""

FORMAT_LABELS = {
    'auto': 'Otomatik seçim (paketleme formunda doğrulanır)',
    'setup': 'Windows kurulum dosyası (Setup.exe)',
    'portable': 'Taşınabilir paket (Portable)',
}


def package_context(profile, *, application='', version='', package_format='auto'):
    """Preview source-derived values only; never imply a package exists."""
    profile = profile if isinstance(profile, dict) else {}
    def known(value, fallback):
        return str(value).strip() if value is not None and str(value).strip() else fallback
    return {
        'Uygulama': known(profile.get('name') or application, 'Uygulama seçilmedi'),
        'Paket sürümü': known(profile.get('version') or version, 'Sürüm belirlenmedi'),
        'Teknoloji': known(profile.get('technology'), 'Kaynakta algılanmadı'),
        'Çıktı biçimi': FORMAT_LABELS.get(package_format, FORMAT_LABELS['auto']),
        'Paket kanıtı': 'Paket ve SHA-256 henüz doğrulanmadı',
    }
