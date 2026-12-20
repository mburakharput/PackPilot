> **Güncel kaynak adayı: `r441-stage14-source-delivery-2026-12-17` (uygulama 1.3.29).** Geçerli durum ve kabul sınırları: [GELISTIRME_DURUMU.md](GELISTIRME_DURUMU.md) ve [Aşama 14 teslim raporu](evidence/STAGE14_FINAL_DELIVERY_2026-12-17.md). Kaynak teslimi ürün/yayın kabulü değildir.

# Güncelleme ve uyumluluk

Uygulama 1.3.29, temel r441. Dinamik Rust/Tauri sürüm davranışı korunur. Kaynak düzeltmesi kurulu sürüm numarasını artırmaz. Eski istemcide otomatik yükseltme için aynı sürümü yeniden yayımlamayın.

Şema 1 ve ASCII hex Ed25519 imzası korunur. İmzalı name alanı, uygulama, etiket, artan sürüm, boyut ve SHA-256 doğrulamasını birlikte kullanın. Depo kimliğinin doğru uygulamaya ait olduğunu denetleyin. Manifest içindeki yeni bir anahtarı kendiliğinden güvenilir saymayın.

Yerel anahtar değişimi için secure_update.approve_manifest_rotation açık onay, mevcut güven kökünün imzaladığı geçiş belgesi ve kurulu köprü sürümü ister. Kontroller sıralama, uygulama ve anahtar eşleşmesini kapsar. Ağdan otomatik anahtar edinilmez. Özel anahtar dağıtmayın. Politika dosyasının tümünün eski kopyayla değiştirilmesine karşı işletim sistemi düzeyinde koruma ve gerçek eski istemci kabulü eksiktir.

Eski, girdi bağı bulunmayan genel işlerde kanıtı yeniden üretin. İmzalı makbuzu elle düzenlemeyin. Kesintide önce aktif alt süreçlerin durduğunu ve doğru işin seçildiğini doğrulayın. Yerel kurtarmayı açık onayla başlatın. Yayın durumunu GitHub ile uzlaştırmadan tekrar yüklemeyin. Kanal ve mimari için gerçek çoklu istemci dağıtımı açık kalmıştır.

## r441-audit-08

Mevcut uzak taslak/yayın kaydı varken yerel geri alma engellenir. Aynı taslak için kayıtlı uzak kimlik, dosya özeti ve boyut yeniden doğrulanmalıdır. Kimliği eksik eski taslakların otomatik devamı kapalıdır; uzak kayıt ayrıca incelenmelidir.

## r441-audit-09

Yeni json5/tomlkit bağımlılıkları eski frozen 1.3.29 tabanında bulunmayabilir. Yeni tam Setup üretimi ve güncelleme kabulü yapılmadan yalnız kod paketi olarak yayımlamayın. Şema 1 manifest, Ed25519 ve önceki schema-2 taban sınırı değiştirilmedi.
