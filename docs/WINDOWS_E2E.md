# Gerçek Windows uçtan uca testleri — çalıştırılmadı

Python testleri, sahte GitHub sınırıyla bütünleşik test ve PyInstaller derleme denemesi aşağıdaki testlerin yerine geçmez. Kullanıcının gerçek makinesinde otomatik kurulum/kaldırma yapılmadı.

1. Yalıtılmış Windows x64 ortamında Test-Windows.ps1 ile kaynak testlerini çalıştırın. Sembolik bağlantı testleri için gerekli Windows yetkisinin bulunduğu bir test ortamı gerekir.
2. Gerçek özel depodan yeni iş oluşturun; iş kimliği, kaynak commit'i ve beklenen sürümü kaydedin. Testten sonra değiştirilen kaynağın derlemeyi engellediğini doğrulayın.
3. Gerçek proje testlerini ve EXE/Setup veya eklenti ZIP derlemesini çalıştırın. Kesin çıktı adını, boyutunu, sürümünü ve SHA-256 değerini saklayın.
4. Paketi yalıtılmış sistemde kurun. Program Files konumunu ve uygulamanın açıldığını doğrulayın; ortam/oturum/makine bilgilerini ve logları saklayın.
5. Önceki yayımlanmış sürümden gerçek güncelleme yapın. Kullanıcı verilerini, kurulum kimliğini ve güncelleyicinin gerçekten kullandığı açık anahtarı doğrulayın. Sadece PEM dosyası bulmak yeterli değildir.
6. Kanalizasyon'da mevcut depo/EXE/geçiş etiketi kimliğini ayrıca kontrol edin. Önceki sürümün farklı anahtara güvendiği durum otomatik uyumlu kabul edilmez.
7. Kaldırmayı yalnız yalıtılmış ortamda test edin. Kurulum, Program Files, açılış, yükseltme, veri koruma ve kaldırma için ayrı kanıt dosyaları kaydedin.
8. Kanıtı bağımsız test doğrulayıcısının Ed25519 imzasıyla bağlayın. windows_install_test_gate.py schema-1 biçimini, paket özetini ve installed_updater_key_sha256 alanını denetler. Yerel beyan yayın yetkisi değildir.
9. Gerçek GitHub taslağı/yayını, runner kaydı ve Actions için ayrıca açık kullanıcı onayı gerekir. Bu kurtarma oturumunda bu işlemler yapılmadı.
10. Yayın ileride ayrıca onaylanırsa taslağın tüm uzak dosyalarını indirilmiş baytlar üzerinden doğrulayın. Yayından sonra tekrarlayın. Temizliğin yalnız ilgili Jobs/job-* klasörünü kaldırdığını; diğer işlerin, kullanıcı dosyalarının ve anahtarların korunduğunu gerçek ortamda sınayın.

Öğretmen Asistanı ve Video Rip Studio'nun gerçek derleme tarifleri doğrulanmadan Windows EXE üretimi başarılı sayılmamalıdır. Tarifi bulunmayan ürün için hayalî otomatik derleme açılmadı.
