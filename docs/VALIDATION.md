# Doğrulama sonucu — 1 Kasım 2026

- Tam kaynak test koşusu: **448 başarılı, 0 başarısız, 9 atlanan**, ayrıca **8 başarılı alt test**.
- 9 atlanan test Windows sembolik bağlantı oluşturma yetkisinin bulunmaması nedeniyle çalıştırılamadı. Bunlar geçmiş sayılmaz. Yetkili Windows veya destekli başka bir ortamda ayrıca çalıştırılmalıdır.
- Python kaynak derleme kontrolü, modül import kontrolleri, Test-Windows.ps1 sözdizimi ve Qt arayüz oluşturma kontrolü başarılı.
- Son kaynakla Windows x64 PyInstaller onedir deneme EXE derlemesi başarılı. EXE yalnızca derleme kontrolüdür; tam uygulama/kurulum uçtan uca testi değildir ve kaynak ZIP'ine dahil edilmez. Özet ve boyut build-smoke-result.json içindedir.
- Yerel iş → JUnit → sentetik PE → sentetik anahtarla paket/manifest/kayıt imzası → sahte GitHub taslağı → tam uzak dosya özeti denetimi → son onay kapısı → yayın sonrası denetim bütünleşik testi başarılı. Değiştirilmiş uzak paketle yayının engellendiği de sınandı.
- İşaretli iş temizliği, başka işleri koruma, değiştirilmiş sahiplik kaydı, anahtar bulunan klasörü silmeme, aynı işte eşzamanlı işlem yasağı ve başarısız yeniden denemede eski başarıları iptal etme testleri başarılı.

## Kullanılan ortam

Windows x64; Python 3.13.15; pytest 9.2.0; PySide6 6.12.0; cryptography 50.0.2; PyYAML 6.0.3; PyInstaller 6.22.3. cryptography üst sınırı test edilen 50 serisini kapsayacak şekilde <51 olarak güncellendi. Diğer Python/bağımlılık sürümleri bu oturumda ayrıca denenmedi.

Windows'ta final-handle dosya adı sorgusu izin hatası veriyordu. path_safety.py alternatifinde her yol bileşeninin okunabilir mevcut öznitelikleri denetlenir; herhangi bir reparse point reddedilir. Öznitelik okunamaması veya eksik bileşen hâlâ hatadır. Test için güvenlik denetimi kaldırılmadı. Bunun için ayrı olumsuz durum testleri eklendi.

E-Okul testlerinin Git güven istisnası yalnızca test başına oluşturulan sentetik depo yoluyla sınırlandı; genel safe.directory=* ayarı yapılmadı.

## Yapılmayan gerçek testler

Gerçek kurulum, eski sürümden güncelleme, veri koruma, kaldırma, gerçek kullanıcı anahtarlarıyla imzalama, kurulu EXE'nin güven anahtarı, gerçek GitHub taslağı/yayını ve gerçek yayın sonrası temizlik yapılmadı. Actions/runner kaydı başlatılmadı. Ayrıntı: WINDOWS_E2E.md.

## Kanıt

validation-results.xml ham JUnit çıktısını içerir. SOURCE_INVENTORY.md tarihî dosya adlarını eşler; RECOVERY_MATRIX.md davranışları ve açık doğrulama sınırlarını gösterir. Eski 529 testin birebir kaynakları bulunmadığı için sayısal eşitlik veya birebir tarihî kod kurtarması iddia edilmez.

## Son sohbet karşılaştırması

FINAL_CONVERSATION_COMPARISON.md satır bazında tespit edilen farkları ve tamamlanan bağlantıları içerir. Node/Python test seçimi, test tarifi özetinin yeniden denetlenmesi, kaynak commit kaydı, SHA-256 yan dosyasının içeriği, ayrı taslak doğrulama ve aday metadata hata durumunda dosyaları koruma son koşuya dahildir.
