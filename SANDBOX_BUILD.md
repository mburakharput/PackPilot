> **Güncel kaynak adayı: `r441-stage14-source-delivery-2026-12-17` (uygulama 1.3.29).** Geçerli durum ve kabul sınırları: [GELISTIRME_DURUMU.md](GELISTIRME_DURUMU.md) ve [Aşama 14 teslim raporu](evidence/STAGE14_FINAL_DELIVERY_2026-12-17.md). Kaynak teslimi ürün/yayın kabulü değildir.

# Windows Sandbox derleme adayı (deneysel CLI)

Bu yol **Windows 11 24H2 ve üzeri**, etkin Windows Sandbox özelliği ve resmi `wsb.exe` CLI gerektirir. PackPilot sistem özelliği açmaz, SDK kurmaz ve izolasyonsuz derlemeye geçmez. Bu revizyonda gerçek Windows ortamında denenmedi. Uzman/Oto/Yayın Merkezi üretim hattına bağlanmadı; normal iş makbuzu veya yayın yetkisi üretmez.

Microsoft CLI ve WSB yapılandırma referansları:
- https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/windows-sandbox-cli
- https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/windows-sandbox-configure-using-wsb-file

## Kullanım

Ayrı temiz kaynak ve **taşınabilir, önceden hazırlanmış ve güvenilirliği kullanıcı tarafından kontrol edilmiş SDK** dizinleri oluşturun. Kullanıcı profili, Git geçmişi, özel anahtar, sertifika, token, `.npmrc`, `.pypirc`, `.netrc`, `.env*`, `.ssh`, `.gnupg`, `.aws`, `.azure`, `.kube`, `.docker`, `.config`, `.vault`, `.terraform.d`, servis hesabı anahtarları veya kişisel klasörleri kullanmayın. Girdi tarayıcısı bu bilinen hassas yol/uzantıları reddeder; bu kontrol gizli bilgi bulunmadığına dair mutlak garanti değildir. Derleme aracının, bağımlılıkların ve SDK'nın ağsız ortamda çalışması gerekir; mevcut kurulu MSVC/SDK klasörünü kopyalamak tüm kurulum gereksinimlerini karşılamaz. Tarife özgü SDK kurulumu veya bağımlılık hazırlama bu sürümde otomatik değildir. Gizli bilgi taraması kesin gizli bilgi yokluğu garantisi vermez; paylaşılacak her dosyayı inceleyin.

Ana sistem uygunluğunu, oturum açmadan bakın. `suitable` yalnız WindowsSandbox.exe görünürse doğrudur. `cpu_quota_supported` ve `disk_quota_supported` bu yolda her zaman yanlıştır. `host_fallback` yanlıştır: özellik yoksa ana sistemde derleme yapılmaz. Bu rapor gerçek kabul değildir ve Uzman/Oto hattını açmaz.

```powershell
python tools/run_sandbox_build.py status
```

Özetleri hesaplayın:

```powershell
python tools/run_sandbox_build.py fingerprint C:\PP-Input\Source
python tools/run_sandbox_build.py fingerprint C:\PP-Input\SDK
```

Aşağıdaki örnek **şema** gerçek bir SDK/tarif değildir. `source_sha256` ve `sdk_sha256` değerlerine ilk adımda hesaplanan 64 küçük harfli hex özeti girin. `tool` SDK klasörüne göre, `output_dir` çalışma kopyasına göre, `entry` çıktı klasörüne göre güvenli göreli yoldur. Argümanlar yalnız misafirde çalıştırılır; hazır SDK'nıza göre belirleyin. Çıktı dizini kaynağın içinde önceden var olmamalıdır.

```json
{
  "schema": 1,
  "source_sha256": "<onaylı kaynak özeti>",
  "sdk_sha256": "<onaylı SDK özeti>",
  "tool": "bin/builder.exe",
  "args": ["--release"],
  "output_dir": "dist",
  "entry": "Demo.exe",
  "architecture": "x64"
}
```

Onayladığınız tarifi ayrı JSON dosyasına kaydedip, var olmayan bir aday klasörü seçin:

```powershell
python tools/run_sandbox_build.py run C:\PP-Input\Source C:\PP-Input\SDK C:\PP-Input\recipe.json C:\PP-Output\Candidate --approve-isolated-build --timeout 900 --memory-mb 4096
```

Komut ayrı bir Sandbox oturumu açmaya çalışır. Ağ ve yönlendirmeler kapalıdır; kaynak, SDK ve kontrol kopyaları salt okunur, yalnız yeni karantina çıktı dizini yazılabilirdir. Kaynak/SDK orijinalleri eşlenmez. Belirlenen oturum kimliği dışında durdurma yapılmaz. Başarılı durdurma sonrası içerik, tam dağıtım envanteri, boyut ve PE mimarisi kontrol edilir. `candidate.json` her zaman `untrusted_candidate`, `execution_authorized=false`, `publication_authorized=false` ve `acceptance_verified=false` durumundadır; tek başına güvenilir derleme, imza veya kurulum kanıtı değildir. Çıktıyı ana sistemde otomatik çalıştırmayın.

Süre sınırı Sandbox'ın başlatılmasından sonraki derleme beklemesi içindir; başlatma ve durdurma çağrıları ayrı 60 saniye ile sınırlıdır. Ctrl+C durumunda yalnız bu oturumu kapatmaya çalışır. Kapanış belirsizse, kimlik ve karantina yolu gösterilir ve bağlı dizin silinmez. Bekleme sırasında yeni günlük satırları ilerleme ile aktarılır; günlük metni başarı sayılmaz. Başarısız oturumun günlükleri inceleme için kalır. Çıktı büyüklüğü periyodik olarak kontrol edilir; WSB yazılabilir paylaşımına **sert disk kotası veya CPU sınırı** uygulanmaz. Bu nedenle sert kaynak sınırı zorunlu ise bu deneysel yolu kullanmayın. Kullanıcı profili kökleri (Masaüstü, Belgeler, AppData, `.ssh` ve benzeri) girdi olamaz; geçici çalışma klasörü bu yasağın dışında kalır. İsteğe bağlı `product_version` verilirse ana sistem, aktarılan EXE ProductVersion alanını eşleştirir; alan yoksa veya uyuşmazsa aday teslim edilmez. Sürüm istenmezse rapor `product_version_verified=false` kalır. `entry_size` ve `entry_sha256` her adayda vardır. Windows'a özgü NTFS yeniden yönlendirme ve gerçek Sandbox kabulü hâlâ açıktır; aday Uzman veya Oto Mod hattına bağlanmaz.
