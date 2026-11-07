# Package Pilotage 1.2.7 — Aşamalı kabul kaydı

## 1. Projelerim: uygulandı; gerçek GitHub oturumu henüz denenmedi

- `Projelerim → GitHub hesabımdan ekle` GitHub CLI'nin mevcut oturumunu **salt okunur** doğrular; kullanıcının erişebildiği depoları listeler, arama/çoklu seçim sunar. GitHub kimlik bilgilerini veya tokenları kaydetmez. Ağ işlemi QThread üzerinde yapılır.
- Yerel proje için ZIP ya da klasör dosya yolunu kaydeder, depoları/yerel kaynakları yinelenmeden saklar ve liste kaydı kaldırılınca kaynak dosyalarını silmez.
- Kayıtlı projede `Paket hazırla` ile tek seferlik kaynak seçimindeki aynı genel paketleme formu açılır. Başlatmak kullanıcı onayı gerektirir.
- Kaynak listesi kayıt yoksa boş başlar; eski kullanıcılardaki mevcut proje profilleri korunur.
- Proje kaydında teknoloji tarifi çalıştırılmaz; kaynak seçildikten sonra paketlemede tespit edilir.

### Kontroller

- 84 ilgili pytest testi başarılı (Linux/Python 3.13 test ortamı).
- Kaynak olarak gerçek Paketleme Merkezi klasörü kaydedilip Python teknolojisi algılandı; kaydı kaldırınca `main.py` yerinde kaldı.
- GitHub API ayrıştırma, mükerrer kayıt ve yetkisiz oturum hataları test çiftleriyle doğrulandı.

**Eksik kabul:** Bağlı Windows bilgisayarında `gh auth status`, gerçek GitHub depo listesi, çoklu seçim ve özel depodan klonlama uçtan uca denenmedi. GitHub özel depolarında ayrıca `gh auth setup-git` kimlik yardımcısı yapılandırması gerekebilir. Bu kanıt olmadan 1. aşama 'doğrulandı' sayılmaz.

## 2–8. aşamalar

Önceki sürümlerde teknoloji algılama, bazı derleme tarifleri, çıktı doğrulaması, Windows test merkezi, GitHub Actions ve taslak yayın modülleri mevcuttur. Bu pakette 2–8. aşamalarda yeni uçtan uca değişiklik veya canlı kabul yapılmadı. **Durum: Henüz denenmedi.** Birinci aşamanın canlı kabulü tamamlanmadan sonraki aşamalar başlamamalıdır.

## Güvenlik

- Repo listelemek gönderi veya yayın işlemi yapmaz.
- Seçim onayından önce proje kaydı yoktur.
- Yerel kaynaklar yalnızca kaydedilir; kayıt silmek kaynağı silmez.
- GitHub tokenları günlüğe yazılmaz.
- Önceki güvenli derleme ve yayın kapıları korunmuştur.
