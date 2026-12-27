"""Current-section label for the compact journal; no verification side effects."""


def section_for_operation(description, kind='', pending=None):
    phase = pending.get('phase') if isinstance(pending, dict) else None
    if phase == 'test':
        return 'Test Merkezi'
    if phase == 'build':
        return 'Derleme ve Paketleme'
    text = (str(description) + ' ' + str(kind)).casefold()
    if any(word in text for word in ('yayın', 'github', 'draft', 'publish', 'taslak')):
        return 'GitHub Yayını'
    if any(word in text for word in ('imza', 'sign', 'ed25519')):
        return 'Dijital İmzalama'
    if any(word in text for word in ('delta', 'sözleşme', 'contract')):
        return 'Delta / Sözleşme'
    if any(word in text for word in ('runner', 'actions')):
        return 'GitHub Runner'
    if any(word in text for word in ('araç', 'tool', 'kurulumu')):
        return 'Araç Kontrolü'
    if any(word in text for word in ('kurtar', 'recover', 'kilit')):
        return 'İş Kurtarma'
    if any(word in text for word in ('test', 'pytest')):
        return 'Test Merkezi'
    if any(word in text for word in ('derle', 'build', 'paket')):
        return 'Derleme ve Paketleme'
    if any(word in text for word in ('proje', 'yapılandır', 'teknoloji')):
        return 'Proje Kontrolü'
    return 'Kaynakları Hazırlama'
