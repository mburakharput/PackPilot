> **Güncel kaynak adayı: `r441-stage14-source-delivery-2026-12-17` (uygulama 1.3.29).** Geçerli durum ve kabul sınırları: [GELISTIRME_DURUMU.md](GELISTIRME_DURUMU.md) ve [Aşama 14 teslim raporu](evidence/STAGE14_FINAL_DELIVERY_2026-12-17.md). Kaynak teslimi ürün/yayın kabulü değildir.

# Denetim takibi · 13 Aralık 2026

Regresyon sütunu kontrol kapsamını gösterir. Sayısal sonuçlar ve istisnalar REGRESYON.md içindedir. Açık kabul bulunan satırlar tamamlanmış sayılmaz.

|No|Konu|Kaynak|Entegrasyon|Regresyon|Windows kabulü|
|---|---|---|---|---|---|
|1|Önbellek dışına silme|Sahiplik ve bağlantı kontrolü; durum kilidi tek bağlantı|clear ve kota|Linux çoklu bağ testi geçti|NTFS yarış testi açık|
|2|Ortak motor aşamaları|Aşamaya bağlı etkin kilit ve ön koşullar|Derleme, imza, yayın kapıları|Linux bileşik ve yanlış aşama testleri geçti|Kesinti kabulü açık|
|3|İşlem kanıtları|Girdi/makbuz özeti; tek bağlantı; ortak okuma kilidi; durum ve kanıt I/O kimliği|Teslim ve ortak durum/kanıt okuyucu|Linux dosya değişimi ve hard link reddi|Uçtan uca açık|
|4|Derleme önbelleği|SHA-256 ve kota|Ürün tekrar kullanımı kapalı|Şema ve kota|Sıcak derleme açık|
|5|GitHub bütünlüğü|Özet, kayıtlı taslak kimliği, uzak kaydı koruma|Yönetilen taslak devamında yeniden doğrulama|Yerel taklit|Canlı GitHub açık|
|6|İş ayrımı|Uygulama ve teknoloji bağı|İş incelemesi|Kimlik değişimi|Eşzamanlı kabul açık|
|7|Import yolları|Eksik başvurular giderildi|Paket ve modül yükleme|Sözdizimi, UI|EXE açıldı|
|8|Regresyon başlatıcısı|Qt eklentisi, ayrı dizin|PowerShell ve pytest|79 modül|Tam koşu açık|
|9|Rust ve Tauri haritası|Kök sınırı, bileşenler, JSON5/TOML, Windows overlay ve sürüm referansı|Ortak sürüm dönüşümü ve önizleme|Rust hedefli plan/regresyon|Tauri Setup açık|
|10|Üç çalışma modu|Ortak kapılar|Bazı yollar ayrı|Seçili akışlar|Üç mod eşliği açık|
|11|SDK ve mimari|Hedef PE kontrolü|Araç merkezi|Küçük derleme|x64 kısmi|
|12|Arayüz yanıt süresi|Mevcut işçiler|Tam geçiş yok|Qt olay döngüsü|Uzun yük açık|
|13|CVE, SBOM, Authenticode|Denetlenen girdi özeti, Python sürüm eşleşmesi|Servis ve aday dosya; yayın kapısı açık|Taklit CVE ve değişen girdi regresyonu geçti|Gerçek sertifika ve ağ kabulü açık|
|14|Anahtar rotasyonu|İmzalı geçiş zinciri|Yerel politika ve güncelleme|Tekrar, köprü|Eski kurulum açık|
|15|İzolasyon|Ağsız WSB CLI yürütücüsü ve aday doğrulaması|Deneysel CLI; üç moda bağlı değil|Taklit oturum, iptal, kimlik, PE ve bağlantı testleri geçti|Gerçek VM açık|
|16|Mimari ve kanal|Mevcut hedef kontrolleri|Kanal yayını eksik|PE örnekleri|x86 ve ARM64 açık|
|17|Teknoloji yeterliliği|Adaptör sicili|Otomatik terfi yok|Statik kontrol|Kayıt zinciri açık|
|18|Tam regresyon|Yeni hedef kapsamı|Parçalı sonuç|360/360 Linux|Tam Windows koşusu açık|
|19|Windows kabulü|PyInstaller|Başlatma|Smoke|Kurulum açık|
|20|Belgeler ve metadata|Rapor ve envanter|Paket metadata|Özet karşılaştırması|Dağıtım açık|

Güncel revizyon: r441-audit-09. Kalan kapılar ve Windows kabulü tamamlanmadı.
