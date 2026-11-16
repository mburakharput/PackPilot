"""Unified sidebar structure; routes reuse existing application screens."""

NAVIGATION_GROUPS = (
    ('home', 'Ana Sayfa', (('home-overview', 'Genel Bakış'),)),
    ('automatic', 'Otomatik Mod', (
        ('auto-source', 'Otomatik yayın'),
    )),
    ('manual', 'Uzman Modu', (
        ('expert-source', 'Kaynak Yönetimi'),
        ('expert-config', 'Proje Yapılandırması'),
        ('expert-customize', 'Paket Yapılandırması'),
        ('expert-test', 'Test Merkezi'),
        ('expert-build', 'Derleme Merkezi'),
        ('expert-package', 'Paketleme Merkezi'),
        ('expert-sign', 'İmza ve Güvenlik'),
        ('expert-release', 'GitHub Yayını'),
    )),
    ('release-center', 'Yayın Merkezi', (('publish-home', 'İşlem Seçimi'),)),
    ('history', 'İşlem Geçmişi', (
        ('history-queue', 'Aktif İşlemler / Kuyruk'),
        ('history-records', 'Geçmiş İşlemler'),
        ('history-evidence', 'İş Kanıtları'),
    )),
    ('settings', 'Ayarlar', (
        ('settings-appearance', 'Görünüm'),
        ('settings-packaging', 'Paketleme'),
        ('settings-profile', 'Geliştirici Profili'),
        ('settings-tools', 'Gerekli Araçlar'),
        ('settings-github', 'GitHub Bağlantısı'),
        ('settings-update', 'Güncelleme'),
    )),
)

LEGACY_GROUPS = {
    'package': 'manual', 'projects': 'release-center',
    'windows': 'manual', 'queue': 'history',
    # Legacy deep links remain addressable; the release navigation itself has one entry.
    **{route: 'release-center' for route in (
        'publish-register', 'publish-projects', 'publish-new', 'publish-source',
        'publish-versions', 'publish-drafts', 'publish-published',
        'publish-jobs', 'publish-repos')},
}


def group_for(route):
    if route in LEGACY_GROUPS:
        return LEGACY_GROUPS[route]
    for key, _, children in NAVIGATION_GROUPS:
        if route == key or any(child_key == route for child_key, _ in children):
            return key
    return None
