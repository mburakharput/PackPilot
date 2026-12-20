> **Güncel kaynak adayı: `r441-stage14-source-delivery-2026-12-17` (uygulama 1.3.29).** Geçerli durum ve kabul sınırları: [GELISTIRME_DURUMU.md](GELISTIRME_DURUMU.md) ve [Aşama 14 teslim raporu](evidence/STAGE14_FINAL_DELIVERY_2026-12-17.md). Kaynak teslimi ürün/yayın kabulü değildir.

# Mühendislik programı · 13 Aralık 2026

Önceki altı kapsam dosyası ve değişiklik günlüğünden yeniden gruplandı. Özgün 12 başlığın birebir listesi bulunamadı. Parantezler denetim numarasıdır. Regresyon sütunu kontrol kapsamını gösterir. Sayısal sonuçlar ve istisnalar REGRESYON.md içindedir. Açık kabul bulunan satırlar tamamlanmış sayılmaz.

|No|Konu|Kaynak|Entegrasyon|Regresyon|Windows kabulü|
|---|---|---|---|---|---|
|1|Kaynak bağlamı ve grafik (9)|Kök sınırı, bileşenler|Grafik ve sürümleme|Rust hedefli|Tauri Setup açık|
|2|Teknoloji adaptörleri (17)|Adaptör sicili|Otomatik terfi yok|Statik kontrol|Kayıt zinciri açık|
|3|İşlem motoru (2)|Aşamaya bağlı etkin kilit|Derleme, imza, yayın|Kapı testleri|Kesinti kabulü açık|
|4|Kanıt ve kurtarma (3)|Girdi ve makbuz özeti; salt okunur kilit|Teslimde yeniden inceleme; uzak kaydı koruma|Sahte alan, değişen kayıt reddi|Uçtan uca açık|
|5|Önbellek (4)|SHA-256 ve kota|Ürün tekrar kullanımı kapalı|Şema ve kota|Sıcak derleme açık|
|6|SDK yönetimi (11)|Hedef PE kontrolü|Araç merkezi|Küçük derleme|x64 kısmi|
|7|Arayüz ve günlük (12)|Mevcut işçiler|Tam geçiş yok|Qt olay döngüsü|Uzun yük açık|
|8|Test Merkezi (18)|Hedef kapsamı güncellendi|Parçalı sonuç|360/360 Linux|Tam Windows açık|
|9|İmzalama ve güvenlik (13)|CVE girdi özeti ve sürüm kontrolü; tek bağlantılı kilit|Servis ve aday dosya|Yerel dosya ve taklit ağ testleri|Gerçek sertifika açık|
|10|Güncelleyici (14)|İmzalı geçiş zinciri|Yerel politika ve güncelleme|Tekrar, köprü|Eski kurulum açık|
|11|Yayın ve GitHub (5)|Özet ve kayıtlı taslak kimliği|Aynı taslağı yeniden doğrula; kayıtları koru|Yerel taklit|Canlı GitHub açık|
|12|Paketleme ve kabul (19)|Deneysel WSB CLI, tek bağlantılı dağıtım|Normal üç moddan bağımsız aday üretimi|Taklit Sandbox, PE/dağıtım testi|Gerçek VM, Setup, güncelleme açık|
