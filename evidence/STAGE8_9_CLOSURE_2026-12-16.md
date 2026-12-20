# PackPilot teslim ve açık kabuller — 2026-12-16

## Aşama 8

Aşama 8 kaynak uygulaması tamamlandı: ortak Qt worker kullanımı, pencere kapanışında çalışan işlerin güvenli yönetimi, Test Merkezi gerçek pytest ilerlemesi ve kalan/hata sayaçları, başarısız testleri tek başına yeniden çalıştırma, kaynak özeti eşleşmeli devam, rapor dışa aktarma ve Uzman/Oto Mod durum gösterimleri.

- Hedefli resmi regresyon: **581 geçti, 0 başarısız, 7 atlandı** (588 test; 43 dosya; 52,73 sn).
- Atlananlar: Windows'ta kısıtlı ad/harf duyarsızlığına bağlı 5; platform koruması 1; gerçek derleyici Windows kabul işi 1.
- Kanıt: `evidence/Stage8-targeted-regression.xml`.
- Bu, tam proje regresyonu veya gerçek Windows GUI kabulü değildir. PySide6/gerçek Windows Rust-Tauri kabulü burada tamamlanmadı.

## Sonraki aşamalar

Aşama 9 için yönetilen işe bağlı CVE sonucu kaydı ve açık ağ izni iyileştirildi; ilgili güvenlik/iş akışı testleri **36 geçti, 0 başarısız**. Aşama 9 açık: transitif kapsam, upstream SBOM şemaları ve gerçek SignTool/sertifika kabulü bekliyor. Bu rapor o tarihteki aşama 8–9 durumunun kaydıdır. Güncel kalan işler tek dosyada `CODEX_KALAN_ISLER.txt` içinde tutulur.

## Güvenlik ve yayın durumu

Ed25519 + SHA-256 varsayılanı korunmuştur. Authenticode isteğe bağlıdır. Gerçek Windows'ta doğrulanmayan tarifler için üretim önbelleği kapalı ve allowlist boş; Sandbox ana sisteme fallback yapmaz. Bu ZIP temiz kaynak/development teslimidir; `release_ready=false`, `publication_authorized=false`. Tam regresyon, Windows kabulü ve kurulum/güncelleme kabulü yapılmış sayılmaz.

## Aşama 9 devamı — 2026-12-16

- Python CVE denetimi artık transitif çözümlemeyi dışlayan `--no-deps` bayrağını kullanmıyor. Doğrudan sabitlenmiş paketlerin tümü çözüm ağacında doğrulanıyor; tarama sonucu doğrudan/transitif sayıları ve çözümlenmiş ağacın SHA-256 özetiyle kaydediliyor.
- Üretilen CycloneDX 1.5 ve SPDX 2.3 SBOM'ları, yerel ve SHA-256 ile sabitlenmiş upstream JSON Schema kopyalarına karşı Draft 7 ile doğrulanıyor. Ağ üzerinden şema indirme/dereference yok. Kaynak ve hash bilgisi `packpilot_core/schemas/sbom/NOTICE.md` içinde.
- Test: güvenlik/SBOM regresyon grubu **42 geçti, 0 başarısız, 16 kapsam dışı**. Kapsam dışılar seçilen komutun Aşama 9 dışı testleridir.
- Aşama 9 açık: CVE adaptörü bulunmayan ekosistemler yeşil sayılmaz; Maven/Go/NuGet/Dart ve Python lockfile varyantları için tam araç kabulü ile gerçek Windows SignTool/sertifika/zaman damgası kabulü tamamlanmadı. Tam proje regresyonu veya yayın kabulü değildir.

### Aşama 9 ortam kontrolü

- Yerel SignTool sorgusu: bulunamadı (PATH üzerinde yok). Bu nedenle gerçek Authenticode imza ve RFC3161 zaman damgası doğrulaması çalıştırılmadı. Sertifika deposundaki mevcut öğeler bu kabul için kullanılmadı.
- Güncel tekrar: `tests/test_stage9_security_policy.py` + `tests/test_stage11_14_continuation.py`: **36 geçti, 0 başarısız**.

### SignTool keşfi devamı — 2026-12-16

- Windows SDK SignTool PATH dışında `C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\{x64,x86,arm64}\signtool.exe` altında bulundu.
- Uygulama artık PATH ve standart Windows Kits SDK klasörlerini güvenli bağlantı denetimiyle tarayıp SignTool seçim penceresini bulunan SDK aracıyla başlatıyor. PATH değiştirilmedi.
- Gerçek sertifika ile imzalama ve RFC3161 zaman damgası talebi gönderilmedi; doğru sertifika/harici zaman damgası kabul koşulu bu çalışma kapsamında belirlenmiş değil. Bu nedenle Authenticode kabuli hâlâ açık.
- Güncel Aşama 9 + devam regresyonu: **37 geçti, 0 başarısız**.

### Aşama 9 CVE kapsamı devamı — 2026-12-16

- OSV `POST /v1/querybatch` adaptörleri `poetry.lock`, `uv.lock`, `Pipfile.lock`, NuGet `packages.lock.json`, Dart `pubspec.lock` ve Gradle `gradle.lockfile` için eklendi. Her kilitte çözülen tüm sabit paket/sürümler ayrıştırılır; OSV istekleri yalnız paket adı/ekosistem/sürümünü içerir ve 500'lük gruplarla gönderilir.
- API yanıtı sorgu sayısı/sırası, bulgu biçimi ve sayfalandırma belirteci açısından doğrulanır. Yanıt eksik, parser kapsamı belirsiz veya lockfile tarama sırasında değişmişse sonuç temiz olamaz. Paket listesi üst sınırı 5.000.
- Çevrimdışı modda URL açılmadığını, OSV cevap hatasında temiz kararı verilmediğini ve Poetry/uv/Pipfile/NuGet/Pub/Gradle parserlarını doğrulayan regresyonlar eklendi.
- Güncel Aşama 9 + devam testi: **44 geçti, 0 başarısız**. Canlı OSV sorgusu kullanıcı onayı gerektirdiğinden yapılmadı. pnpm/Yarn/Bun ve Go lock girdileri hâlâ desteklenmiyor; gerçek sertifika ile Authenticode/zaman damgası kabuli de açık.

### Aşama 9 lockfile kapsamı — devam 4, 2026-12-16

- OSV adaptörlerine pnpm, Yarn Classic/Berry, Bun metin lockfile ve Go `go.sum` eklendi. Go checksum taraması eş dizindeki `go.mod` bağlamını zorunlu kılar ve her iki dosyanın hash'ini iş kaydına bağlar.
- SBOM envanteri bu lockfile'lardaki çözülmüş paketleri de kullanır. Test Merkezi/sonuç metni, taranan her dosya için ekosistem ve çözülmüş/doğrudan/transitif sayıları gösterir.
- Bun `bun.lockb` ikili biçimi ayrıştırılmadığından `unsupported_ecosystem` durumunda kalır. Maven POM gibi çözümlenmiş sabit lockfile üretmeyen manifestler de temiz CVE sonucu vermez.
- Aşama 9 + devam regresyonu: **50 geçti, 0 başarısız**. Gerçek OSV sorgusu açık kullanıcı onayı gerektirir; bu koşuda yalnız mock yanıtlar kullanıldı. Gerçek Authenticode sertifika/zaman damgası kabuli hâlâ açık.

### Aşama 9 kapsam doğruluğu — devam 5, 2026-12-16

- `package-lock.json` taraması artık `package.json` dosyasını da iş girdisi hash'ine bağlar. npm workspaces/link paketleri saptanırsa geçici audit manifestiyle eksik kapsam taramak yerine açık `unsupported_ecosystem` sonucu verir. `--no-workspaces` kaldırıldı.
- Bun metin `bun.lock` desteği eklendi (Bun v1.2+ formatı; parser JSON5/JSON güvenli ayrıştırması yapar). Eski ikili `bun.lockb` desteklenmiyor.
- Aşama 9 + devam regresyonu: **51 geçti, 0 başarısız**. OSV çağrıları mock edildi; gerçek Authenticode sertifika/zaman damgası kabuli ve canlı kullanıcı onaylı OSV koşusu yapılmadı.

### Aşama 9 npm workspaces ilerlemesi — devam 6, 2026-12-16

- Önceki durumda workspace graph'ı desteklenmiyor olarak reddediliyordu. Artık package-lock'taki her `link` hedefi ve sürümlü workspace kaydı doğrulanıyor; geçici, ağsız çalışma dizininde root/workspace `package.json` dosyaları yalnız kilitlenmiş bağımlılık alanlarından yeniden kuruluyor. NPM audit `--ignore-scripts --package-lock-only` ile çalışır ve workspace devre dışı bırakılmaz.
- Her link hedefi karşılığı olmayan, güvensiz yola giden veya workspace bildirimiyle tutarsızsa fail-closed `unsupported_ecosystem` sonucu verilir. `package.json` hash'i lockfile ile birlikte iş kararına bağlanır.
- NPM audit yanıtının tam `metadata.dependencies.total` sayacı zorunlu; bu sayaç ve package-lock SHA-256'sı kapsam özetinde gösterilir.
- Regresyon: **52 geçti, 0 başarısız** (`tests/test_stage9_security_policy.py` + `tests/test_stage11_14_continuation.py`). Gerçek npm registry/OSV ağı veya zaman damgası çağrısı yapılmadı.

### Aşama 9 Authenticode doğrulayıcı düzeltmesi — devam 7, 2026-12-16

- Gerçek Windows PowerShell 5.1'de `Microsoft.PowerShell.Security` modül otomatik yüklemesi bu ortamda başarısız oluyordu. Authenticode durum okuyucusu artık PATH'teki `pwsh.exe`'yi önce dener, yoksa Windows PowerShell'e geçer.
- Windows SDK `signtool.exe` üzerinde gerçek, salt okunur kabul: `signtool verify /pa /all /tw /v` **1 imza doğrulandı, 0 uyarı, 0 hata**; PackPilot `inspect_authenticode` sonucu `Valid`, zaman damgası `true`. Bu yalnızca Microsoft SDK dosyasının doğrulamasıdır; PackPilot adayı imzası değildir.
- Aşama 9 + continuation regresyonu: **53 geçti, 0 başarısız**.
- Açık: Kullanıcı/uygulama için onaylı sertifikayla yeni aday imzası, RFC3161 sunucusu üzerinden aday zaman damgası, uygulama PE'sinin sonradan Ed25519/SHA-256 kabulü ve canlı OSV sorgusu (UI onayı gerekir). Gerçek imza akışı denenmedi; Aşama 9 henüz kapanmadı.

### Aşama 9 sertifika kullanılabilirliği — 2026-12-16

- CurrentUser\My deposu yalnızca sayısal kontrol edildi: geçerli tarih aralığında, code-signing EKU ve özel anahtarı bulunan sertifika sayısı **0**. Sertifika ayrıntısı dışa aktarılmadı; imza veya sertifika kurulumu yapılmadı.
- Bu nedenle uygulama adayı imzası ve RFC3161 timestamp kabulü, satın alma dayatmaksızın kullanılabilir bir code-signing sertifikası sağlanana kadar ortam engeli.
- Canlı CVE/OSV sorgusu da açık kullanıcı onayına bağlı; bu görevde paket adları/sürümleri dışarı gönderilmedi.

### Aşama 9 sertifika akışı — devam 9, 2026-12-16

- Authenticode eylemi artık imzalama öncesi geçerli tarih aralığı, Code Signing EKU ve private key içeren CurrentUser\My sertifikalarını salt okunur listeler. Sertifika yoksa UI, Authenticode'un isteğe bağlı olduğunu ve Ed25519/SHA-256 akışının etkilenmediğini bildirip durur.
- Sertifika kimliği kullanıcı seçimiyle belirlenir; seçilen sertifika ve harici timestamp servisi ancak sonraki açık onaydan sonra kullanılır.
- Gerçek depoda aday sayısı: **0**. Kod imzası veya dış timestamp isteği yapılmadı.
- Aşama 9 + continuation regresyonu: **54 geçti, 0 başarısız**.

### Aşama 9 sertifika depoları — devam 10, 2026-12-16

- Sertifika seçimi CurrentUser ve LocalMachine `My` depolarını birlikte gösterir. LocalMachine seçilirse SignTool'a `/sm` verilir; CurrentUser için bu bayrak gönderilmez. Geçersiz depo değeri reddedilir.
- Canlı salt okunur sorgu: uygun code-signing + private-key sertifikası **CurrentUser 0, LocalMachine 0**.
- Üç ilgili regresyon grubu: **82 geçti, 0 başarısız** (`test_stage9_security_policy.py`, `test_stage11_14_continuation.py`, `test_r444_job_review_and_authenticode.py`). Bu sayı Aşama 9 tam regresyonu değildir.
- Aday imzası/timestamp, canlı OSV onayı ve tam regresyon açık; Aşama 9 tamamlanmadı.

### Aşama 9 kapanış değerlendirmesi — 2026-12-16

- Kaynak uygulaması, ekosistem adaptörleri, dağıtım dosyalarına bağlı CycloneDX 1.5/SPDX 2.3 üretimi ve sabitlenmiş upstream şemalara çevrimdışı doğrulama tamamlandı. Authenticode varsayılan akışta isteğe bağlıdır; SDK SignTool keşfi ve doğrulaması çalışıyor.
- Son resmi hedefli regresyon: **602 geçti, 0 başarısız, 7 atlandı** (609 test / 43 dosya / 73,02 sn). Kanıt: `evidence/Stage9-targeted-regression-2026-12-16.xml`. Aşama 9 + devam odaklı grup: **56 geçti, 0 başarısız**.
- Kullanıcı canlı OSV sorgusuna izin verdi. Tarama başlatıldı fakat bu kaynakta tam sabitlenmiş lockfile yok; `requirements.txt` sürüm aralıkları içeriyor ve `pip-audit` mevcut değil. Araç doğru biçimde hata verdi; hiçbir paket adı/sürümü OSV'ye gönderilmedi ve temiz CVE kararı üretilmedi.
- Authenticode doğrulaması yalnız Microsoft imzalı SDK SignTool ikilisi üzerinde geçerli. CurrentUser ve LocalMachine depolarında özel anahtarlı uygun Code Signing sertifikası bulunmadığından aday imzalama/zaman damgası kabulü yapılamadı. Sertifika satın alma veya üretme yapılmadı.
- Sonuç: **Aşama 9 kaynak uygulaması tamamlandı; dış ortam güvenlik kabulü tamamlanmadı.** `release_ready=false`, `publication_authorized=false`. Kalan gerçek kabul girdileri: sabitlenmiş tam Python bağımlılık çözüm ağacı ve uygun sertifika bulunduğu Windows makinede aday Authenticode/zaman damgası doğrulaması.
