"""Modern seven-stage expert UI: managed CLI actions are never duplicated."""

EXPERT_ACTIONS = {
    'expert-source': (
        ('Yönetilen GitHub Kaynak İşi Oluştur', 'source'),
        ('Geçici Kaynağı Temizle', ('callback', 'cleanup')),
    ),
    'expert-config': (
        ('Uygulama Kaydını Aç', ('callback', 'project-settings')),
        ('Proje Paketleme Ayarları', ('callback', 'package-source')),
        ('Test ve Derleme Tariflerini Denetle', 'audit'),
        ('Derleme Tarifini Aç', ('callback', 'recipe')),
    ),
    'expert-test': (
        ('Yerel Testleri Çalıştır', 'test'),
        ('Windows Test Merkezi', ('callback', 'windows-test-center')),
        ('Windows Test Planı', ('callback', 'windows-test-plan')),
        ('Windows Test Sonuçları', ('callback', 'windows-test-results')),
        ('Kurulum Kanıtını İncele', ('callback', 'windows-observe')),
    ),
    'expert-build': (
        ('Paketi Derle ve Doğrula', 'build'),
        ('GitHub Actions ile Çalış', ('callback', 'github-actions')),
        ('Yerel Derlemeye Geç', ('callback', 'local-build-mode')),
    ),
    'expert-package': (
        ('Hazır İmzalı Paketi İçe Aktar', 'import-package'),
    ),
    'expert-sign': (
        ('Paketi İmzala', 'sign'),
        ('Güven Anahtarlarını İncele', ('callback', 'trust-scan')),
    ),
    'expert-release': (
        ('Yayın Uygunluğunu Denetle', 'readiness'),
        ('Yayın Planını İncele', 'plan'),
        ('Yayın Dosyalarını Hazırla', 'stage'),
        ('Güncelleme Kayıtlarını İncele', 'metadata'),
        ('Metadata Şema Geçişini İncele', 'migration-review'),
        ('GitHub Taslak Yayını Oluştur', 'draft'),
        ('GitHub Taslağını Doğrula', 'verify-draft'),
        ('Son Yayını Onayla', 'publish'),
    ),
}

assert len(EXPERT_ACTIONS) == 7
