> **Güncel kaynak adayı: `r441-stage14-source-delivery-2026-12-17` (uygulama 1.3.29).** Geçerli durum ve kabul sınırları: [GELISTIRME_DURUMU.md](GELISTIRME_DURUMU.md) ve [Aşama 14 teslim raporu](evidence/STAGE14_FINAL_DELIVERY_2026-12-17.md). Kaynak teslimi ürün/yayın kabulü değildir.

# Güvenlik denetimi

**Yayın engeli sürüyor.** Bu inceleme kapsamlı sızma testi veya tüm bağımlılıklar için temiz CVE sonucu sunmaz.

- İşlem kilidinin sahipliği, önceki aşamaların kanıtları ve iş kimliği yeniden kontrol ediliyor. Genel teslimde girdi özeti, teknoloji, dosya adı ve makbuz tutarlılığı aranıyor. Yerel kanıtlar tam disk değişimine dayanıklı bağımsız güven kökü değildir.
- Önbellek nesnesi tam beklenen konum, anahtar, ekosistem ve bağlantı sayısıyla sınırlandırıldı. Şema, kota ve özet kontrolleri eklendi. Fiziksel bağlantı ve eşzamanlı yol değiştirme kabulü açık. Üretim çıktısı otomatik tekrar kullanıma açılmadı.
- Tarama hatası temiz sonuç sayılmamalı. SBOM için ek Python, Go ve NuGet kilit dosyaları işlendi. Desteklenen biçimlerdeki envanter gerçek çevrimiçi güvenlik denetiminin yerine geçmez.
- Dağıtım SBOM'u CycloneDX 1.5 veya SPDX 2.3 profiliyle oluşturulur. PackPilot kanıtı CycloneDX `metadata.properties` veya SPDX `OTHER` annotation içine yazılır; dağıtım dosyaları standart file component/file kayıtlarıyla ve SHA-256 ile bağlanır. Yerel profil doğrulaması upstream tam JSON Schema doğrulaması değildir.
- İş bazlı `security/policy.json` içinde `require_sbom: true` açıkça ayarlanırsa doğrulanmış Windows Setup için SBOM sidecar zorunlu olur, taslak varlığına otomatik eklenir ve yayın öncesi yeniden doğrulanır. Varsayılan `false` olduğundan mevcut yayın akışı değişmez. `require_clean_cve` ayrıca isteğe bağlıdır.
- Authenticode varsayılan kapalıdır. Sertifika veya SignTool bulunmaması Ed25519 + SHA-256 akışını engellemez.
- Authenticode adayını mevcut hedefin üstüne yazmayan taşıma ile koruma, Ed25519 yayın güveninden ayrıdır. Gerçek imza zinciri kabulü açık.
- Tüm süreçte klasör izinlerini genişleten test müdahalesi kaldırıldı. Gerçek GitHub kimlik bilgileri ve yayın anahtarları testlere eklenmedi.
- İş kilitleri, güvenilir anahtar, SHA-256 veya açık onay eksikse yayına devam etmeyin. Belirsiz uzak durumu önce uzlaştırın.

## r441-audit-07

Durum kilitleri ve dağıtım envanteri çoklu hard link dosyalarını reddeder; kilit açıldıktan ve bekleme sonrasında kimlik kontrolü yapılır. CVE denetiminde anlık girdi kopyası kullanılır, SHA-256 ve Python paket sürümü eşleştirilir. Eksik/değişen girdi temiz sayılmaz. Deneysel Sandbox yolu ayrı aday üretir, yayın yetkisi vermez; ayrıntılar SANDBOX_BUILD.md. Gerçek NTFS yarış, Windows Sandbox, sertifika ve CVE ağ kabulü açık.

## r441-audit-08

İşlem kapıları etkin aşama ile bağlandı. Genel teslim kanıtı ortak okuma kilidi altında yeniden açılır; normal tek bağlantılı iş kayıtları gerekir. Uzak kayıt yerel aşama geçersiz kılınırken silinmez. Kayıtlı taslak kimliği yeniden doğrulanmadan devam edilmez. Gerçek Windows/NTFS ve canlı GitHub kabulü açık.

## r441-audit-09

Ortak JSON kayıtları ve aşama kanıtlarında tek bağlantı, dosya kimliği ve okuma sırasında değişiklik kontrolü. Yinelenen JSON anahtarları ve sonlu olmayan sayılar reddedilir. Yeni Windows kabulü yapılmadı.
