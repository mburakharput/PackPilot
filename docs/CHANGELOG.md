## 1.3.29 · r441-audit-06

İş kanıtları, güven geçişi, önbellek bağlantıları, SDK kontrolleri, karma grafik ve Windows regresyonu güncellendi. Güncel kabul durumu `GELISTIRME_DURUMU.md`, test kanıtları `evidence/` altındadır.

## r438-engineering-06 — Ortak işlem kilitleri ve arayüzden yerel kurtarma

- Genel yönetilen paket üretimi kaynak kopyasından teslim kaydı ve çalışma alanı temizliğine kadar ortak işlem kilidini kullanır. Kesilmiş/aktif işlerin teslim kanıtları kabul edilmez.
- Doğrudan test, derleme, imzalama, taslak, nihai yayın, delta ve temizlik çağrıları ortak iş kilidiyle koordine edilir. İmzala/taslağa devam zincirinde aynı süreç ve iş parçacığına ait geçerli dış kilit yeniden kullanılır.
- Yayın Merkezi üzerinden açık onaylı yerel test/derleme kilidi kurtarması; uzak işlemler ve genel derleme kesintilerinde otomatik tekrar yok.
- 796 seçili regresyon başarılı, 2 Qt senaryosu seçim dışı. Gerçek Windows derlemesi, canlı GUI, tam Setup ve yükseltme kabulü açık.

## r438-engineering-05 — Ortak iş kaydı ve güvenli kesinti kurtarması

- Yönetilen iş aşamaları, süreçler arası kayıt kilidi ve açık onaylı yerel test/derleme kesinti kurtarması ortaklaştırıldı.
- Yayın Merkezi salt okunur iş kanıtı incelemesi ve kilitli iş uyarısı; belirsiz işlem başarılarının reddi.
- 712 seçili test başarılı, iki Qt senaryosu seçilmedi. Ayrıntı: `PACKPILOT_MUHENDISLIK_RAPORU_05.md`.

## r438-engineering-03 — Ortak işlem sonuçları ve güvenli devam

- Kesin çıkış kodu, kanıta bağlı aşama geçişleri ve gösterimleri ortaklaştırıldı; farklı aktif işlem veya değişen sürüm için otomatik devam reddedilir.
- Yayın makbuzu, taslak devamı ve Yayın Merkezi aynı son ve hedefe bağlı makbuzu değerlendirir.
- İmza doğrulama istisnaları ve iptal; paket/yayın yeniden doğrulama hatalarında ilgili günlük satırlarının geçersiz kılınması.
- 553 seçili test başarılı. Tam Windows/Qt kabulü ve klasör mimarisi geçişi açık. Ayrıntı: `PACKPILOT_MUHENDISLIK_RAPORU_03.md`.

## r438-engineering-02 — Genel mühendislik iyileştirmesi

- Ortak aşama tanımları, teknoloji yeterlilik modeli, bağımlılık önizlemesi, Python test ortamı önbelleği, Windows araç zinciri envanteri ve sürüm notu altyapısı.
- 422 seçili test başarılı. Ayrıntı: `PACKPILOT_MUHENDISLIK_RAPORU_02.md`.

## r438-engineering-01 — Genel mühendislik iyileştirmesi

- Ortak kaynak bağlamı, Rust/Tauri frontend testleri, Cargo workspace ve Git kaynak eşitleme düzeltmeleri.
- Ortak PE yapı kontrolü, süreçler arası durum kilidi, Ed25519 ham mesaj okuma ve akış tabanlı güncelleme indirmesi.
- Araç sürüm sorgusu, yeni regresyonlar ve standart test profili güncellemesi.
- 550 seçili test başarılı; 3 atlama. Tam Windows kabulü ve kalan geliştirmeler açık. Uygulama sürümü 1.3.24 korunmuştur.
- Ayrıntı: `PACKPILOT_MUHENDISLIK_RAPORU.md`.

## r438 — Rust ortak aday paketleme

- Cargo bin ve workspace hedef seçimi, standart Tauri 1/2 Cargo/npm akışı, EXE/ZIP/Inno Setup bağlantısı.
- Açık DLL ve ham WASM ZIP seçeneği; geçici target dizini, kaynak sürümü, runtime kaynakları ve çıktı bütünlüğü doğrulamaları.
- 187 hedefli test geçti; gerçek Windows/Rust/Qt kabulü ve özel framework adaptörleri açık. Ayrıntılı teknik sınırlar için `docs/TEKNIK_RAPOR.md`.

# Geliştirme geçmişi

## r438 — Ortak dinamik yayın deposu

Kayıtlı GitHub depo ID ile Python, Electron ve .NET paketlerine kontrollü JSON aktarımı, SHA-256 kaynak kanıtı ve imza/yayın hedefi denetimi eklendi. 116 hedefli test geçti; 11 Qt testi ortam eksikliği nedeniyle ayrıldı. Teknik sınırlar ve güncel kabul durumu için `docs/TEKNIK_RAPOR.md` ve `GELISTIRME_DURUMU.md`.

Eski sürüm ve revizyon notlarının korunmuş kopyası. Güncel kullanım için README.md dosyasına bakın.

---

<p align="center">
  <img src="assets/packpilot-logo.png" alt="PackPilot logosu" width="112">
</p>

<h1 align="center">PackPilot</h1>

<p align="center"><strong>Koddan pakete, kontrollü yayına.</strong></p>

<p align="center">Windows · Python · PySide6</p>

---

> **Belge düzeni:** Eski sürüm raporları eksiksiz olarak [birleştirilmiş geliştirme geçmişinde](docs/GELISTIRME_GECMISI.md) saklanır. Güncel test başlangıcı `Testi-Baslat.bat`, ayrıntılı test yürütücüsü `Test-Tam-Regresyon.ps1` dosyasıdır.

> **r427 geliştirme adayı:** Karma Python/Node tam doğrulama ayrıntıları için `docs/GELISTIRME_GECMISI.md`. Windows uçtan uca kabul bekleniyor.

## r438 — Python, Electron ve .NET masaüstü paketleme

- Seçilen PyInstaller tarifi derlemede kullanılır. PySide6, PyQt6 ve PyQt5 açılış denetimi kendi Qt bağını kullanır.
- Electron Windows tarifi paket yöneticisini, lockfile'ı ve Builder/Forge seçimini önceden denetler. Forge Windows hedefini açıkça seçer.
- .NET paket adayı test projelerini dışarıda bırakır. WPF ve WinForms hedef çerçevesi paketleme öncesinde denetlenir.

## r438 — Otomatik Mod paket kimliği ve çıktı klasörü

- Eksik kimlik bilgileri veya geçersiz çıktı hedefi aynı ekranda düzeltilebilir. **Devam et** bekleyen paketleme planını sürdürür.
- Kaynak, GitHub commit'i, bileşen veya aynı yerel klasörün içeriği değiştiğinde geçici kimlik girişleri temizlenir.
- Windows ve PySide6 6.12.0 ile kompakt ve geniş pencereler açık ve koyu temalarda test edildi.

## r425 — Projeye özgün test motoru ve ortamı (geliştirme adayı)

MediaSist benzeri tanınan unittest regresyonu, Node lockfile paket yöneticisi, diğer dillerin yerel test araçlarının seçimi, Python için güvenli içerik anahtarlı venv ve araç ön kontrolü eklendi. Sınırlar ve doğrulama: `docs/GELISTIRME_GECMISI.md`.

---

## r424 — Dual Studio test performansı tanılama (isteğe bağlı)

MediaSist'in `tests/test_dual_studio_1.py` dosyasındaki on testi, orijinal kaynakta doğrudan pytest (A), geçici kopyada doğrudan pytest (B), aynı geçici kopyada PackPilot `shared_test_execution.run_project_test` (C) ile **sırayla** karşılaştırmak için `Test-Performans-Tanilama.ps1` kullanın.

PowerShell örneği: `powershell -ExecutionPolicy Bypass -File .\Test-Performans-Tanilama.ps1 -MediaSistSource "C:\...\MediaSist"`. Parametre verilmezse kaynak klasörü istenir. Sonuçlar `Tanilama-Raporlari/<tarih>/RAPOR.md`, `sonuc.json` ve deneme başına `.log` / `.xml` dosyalarına yazılır. Test projesinin kendisi herhangi bir biçimde optimize edilmez veya değiştirilmez; ancak testlerin orijinal kaynakta çalıştırılması, MediaSist testlerinin kendi olası yan etkilerini engellemez. C denemesi masaüstü Qt günlük yeniden çizim maliyetini içermez; bu sınırlama raporda belirtilir.

---

## r423 — 440 gerçek test üzerinden ilerleme ve toplam test süresi

Her pytest sonuç satırında tamamlanan gerçek test sayısı ölçülerek genel ve aşama ilerlemesi güncellenir. Süre test keşfi dahil test tarifinin çalışmasından itibaren dakika/saniye olarak sonuçta gösterilir. İptal ve hata durumlarında mümkün olan son gerçek süre saklanır. `docs/GELISTIRME_GECMISI.md`.

## r422 — Windows uygulama içi test keşfi düzeltildi

r421'de yalnızca bağımsız modda etkin olan pytest keşfi, Windows uygulamanın enjekte ettiği runner ile atlanıyordu. Artık gerçek uygulama yolu da önce tek seferlik pytest keşfi yapıyor. Detaylar: `docs/GELISTIRME_GECMISI.md`.

## r421 — pytest dosya adı yerine gerçek test keşfi

r420 MediaSist günlüğündeki `test_ass_preview_1.py` için sıfır test (pytest kod 5) sorunu giderildi. Tüm pytest testleri bir kez keşfedilip yalnızca gerçek test içeren dosyalar ayrı süreçlere alınır; kapsam eksikliği başarısız sayılır. Ayrıntı: `docs/GELISTIRME_GECMISI.md`.

## r420 — İzole pytest yardımcı modül importu onarıldı

r419'da `tests/test_ass_preview_1.py` dosyasının `_ass_preview_cases` modülünü bulamaması düzeltildi. Dosya bazlı izolasyon korunuyor; yalnızca çocuk test süreçlerinin kaynak ve test klasörü modül arama yolu eksiksiz hazırlanıyor. Windows MediaSist doğrulaması bekliyor. Bkz: `docs/GELISTIRME_GECMISI.md`.

## r419 — GUI test kilitlenmelerine karşı süreç izolasyonu ve tek canlı çıktı

Qt/PySide6/PyQt kullanan çok dosyalı Python test projelerinde varsayılan pytest tarifi artık her test dosyasını ayrı, sahiplenilmiş süreçte çalıştırır. Açıkça tanımlanmış `packpilot-tests.json` test tarifi önceliklidir; diğer teknoloji testleri ve normal Python projeleri değişmez. Canlı stdout yalnızca bir kez günlüğe yazılır, dosya bazında gerçek ilerleme raporlanır. Kaynak/test girdisi SHA-256 kontrolleri, hata durumunda durma ve iptal korunur. Windows MediaSist'in gerçek uçtan uca kabulü henüz yapılmadı. Ayrıntılar: `docs/GELISTIRME_GECMISI.md`.

## r418 — Aktif test aşaması ve sabit boyutlu günlük

Ayrıntılar: `docs/GELISTIRME_GECMISI.md`. Kaynak hazırlamadan testlere geçişte canlı aşama ve dosya adı güncellenir; ayrıntılı günlük paneli büyütmez. Windows GUI kabulü bekliyor.

## r416 — Varsayılan 900 saniyelik proje testi sınırı kaldırıldı

Ayrıntılar: `docs/GELISTIRME_GECMISI.md`. İptal ve çıktı izleme sürüyor.

## r411 — Kaynak türüne özel alt işlemler ve sade günlük

GitHub ve yerel kaynakların işlem başlıkları ayrıldı; kaynak seçilmeden veya çalıştırılmadan sahte adımlar gösterilmiyor ve sıra numarası tekrar edilmiyor. Ayrıntılar: `docs/GELISTIRME_GECMISI.md`. Windows GUI kabulü bekliyor.

## r409 — İmzalı izin + bağımsız çevrimdışı kabul provası

Bkz. `docs/GELISTIRME_GECMISI.md`. Gerçek Windows kurulumu **devre dışıdır**; canlı güncelleme veya yayın yetkisi verilmez.

> r403–r407 birleşik çalışma: otomatik imzalı eski yayın/yama adayı üretimi ve birleşik yayın ön kontrolü. **Canlı kurulum, sağlık kabulü ve GitHub yayınlama hazır değil.** `docs/GELISTIRME_GECMISI.md` belgesine bakın.

> r402: Ortak yerel Yama EXE üretim arayüzü için `docs/GELISTIRME_GECMISI.md` belgesine bakın. Gerçek kurulum kapalıdır.

## r401 — Yerel Yama EXE üretim köprüsü

Yayın Merkezi > Doğrulanmış İşler içinde operatör onaylı, kurulum/yayın yapmayan Yama EXE üretimi eklendi. Ortak CLI ve plan formatı diğer modlarda yeniden kullanıma uygundur. Ayrıntılar: `docs/GELISTIRME_GECMISI.md`.

## r399 — Ayrı süreçte çevrimdışı sağlık kanıtı

Bu sürüm, izole yama kopyasına ait Ed25519/SHA-256 kanıtını ayrı bir Python sürecinde doğrular; kesinti/hata durumunda geri almayı ister. Canlı PackPilot güncellemesi ve gerçek uygulama açılış kanıtı değildir. Ayrıntılar: `docs/GELISTIRME_GECMISI.md`.

## r394 eksik sürüm yeniden deneme düzeltmesi

İlgili açıklama: `docs/GELISTIRME_GECMISI.md`. Windows: `Test-Tam-Regresyon.ps1`.

## r393 hedefli Windows regresyon düzeltmeleri

11 hedeften kalan 3 hata: Yayın Merkezi gecikmeli yenilemesi ve eksik sürümde Otomatik Mod yönlendirmesi. Ayrıntılar: `docs/GELISTIRME_GECMISI.md`. Önce `Test-Tam-Regresyon.ps1` çalıştırın.

**r321:** Geliştirici Profili kompakt yerleşim yenilemesi (ayrıntı: `docs/GELISTIRME_GECMISI.md`).

**r320:** Geliştirici Profili içinde tüm derleme modları için ortak, kaydedilebilir çıktı klasörü (ayrıntı: `docs/GELISTIRME_GECMISI.md`).

# PackPilot 1.3.24 — Kaynak (r305)

Windows 11 üzerinde PySide6 tabanlı uygulama paketleme, kaynak gönderimi, test, PR ve yayın yönetimi aracı.

## Başlatma

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv\Scripts\python.exe main.py
```

Yalnız uygulama için `requirements.txt`, derleme araçları için `requirements-build.txt` kullanılabilir.

## Çalışma düzeni

Otomatik Mod ve Uzman Modu kaynak seçimi, isteğe bağlı test, derleme, imzalama ve yayın zincirlerini yönetir. Kaynak Gönderimi üzerinden PR hazırlanabilir. PR Yönetimi'nde birleştirme ayrı onaya bağlıdır. Gerçek GitHub depolarındaki workflow ve branch protection kuralları ayrıca geçerlidir.

## İmzalama

Yeni Ed25519 özel anahtar oluşturulurken kullanıcı kayıt klasörünü seçer; mevcut anahtar dosyası da seçilebilir. Özel anahtar PackPilot'ın `assets` klasörüne veya kaynak paketine gömülmez. Uygulama bazlı açık anahtar/yayın profili kayıtları kullanıcı ayar dizininde tutulur. **Mevcut yayımlanmış güncelleyici güven sabitlemeleri korunmuştur; eski ürünlerde anahtar değişikliği bağımsız geçiş gerektirir.**

## Test (r302 — tarifi olmayan Python uygulamasında geçici derleme)

Python uygulamalarında önceden `.spec` yoksa, tek ve güvenli giriş dosyasından PyInstaller komutu çalışma alanında oluşturulabilir; **Uzman Modu > Paket Yapılandırması** ayarları `generic_exe.py` üzerinden uygulanır. Belirsiz giriş dosyası/teknoloji, symlink veya doğrulanmamış test kanıtı engel olmaya devam eder. Eski `local_delivery` akışı kayıtlı projeler için açılmaz.

**Önerilen:** `Testi-Baslat.bat` ile 1 Hızlı, 2 Standart (varsayılan) veya 3 Tam seç. Her testin adı, sonucu ve günlükleri canlı izlenebilir.

- **Hızlı (Quick):** 10 kritik test modülü; günlük değişiklikler için.
- **Standart (Standard):** 38 modül; işlevsel kontrol ve güvenli yayın akışları için.
- **Tam (Full):** 553 test modülünün tümü; isteğe bağlı yayın öncesi derin regresyon.

```powershell
.\Test-Tam-Regresyon.ps1 -Suite Standard -InstallDependencies
.\Test-Tam-Regresyon.ps1 -Suite Quick
.\Test-Tam-Regresyon.ps1 -Suite Full
```

Eski `Tam-Testi-Baslat.bat` **tam** regresyonu çalıştırmaya devam eder. r295 kapsamında eski tasarım kurallarını zorlayan 5 dosya gerçekten kaldırıldı; geçerli doğrulamaları bir güncel dosyada birleştirildi. Güvenlik ve geçmiş hata regresyonlarının diğer testleri tam profilde korunuyor.

GitHub Actions → `Manual Tests` → `Run workflow` altında `quick`, `standard` veya `full` manuel seçilebilir. `push` ve `pull_request` otomatik tetikleyicisi bulunmaz.

Güncel teknik bilgiler, değişiklikler, test kapsamı ve güvenlik sınırları: [TEKNIK_RAPOR.md](TEKNIK_RAPOR.md).


### Windows tam regresyon Python secimi (r291)

`Tam-Testi-Baslat.bat`, `Test-Tam-Regresyon.ps1 -InstallDependencies` komutunu calistirir.
Betik once acikca verilen `-PythonPath` yolunu, sonra bu kaynak klasorundeki
`.venv\Scripts\python.exe` dosyasini arar. Kalici `PACKPILOT_TEST_PYTHON`
degiskeni eski, artik var olmayan bir klasoru gosteriyorsa bu deger yok sayilir ve
bu projenin `.venv` ortami Python 3 ile olusturulur. Acikca verilen yanlis
`-PythonPath` ise hata olarak bildirilir. Testler basarili sayilmaz.


### Tam testlerde canli ilerleme (r292)

`Tam-Testi-Baslat.bat` calistirildiginda her testin adi, sonucu ve anlik basari/hata sayaclari dogrudan konsolda gorunur. Ayrintili gunlukler `test-sonuclari/` altinda saklanir.

### r295 gerçek test temizliği

- 5 eski arayüz sözleşmesi test dosyası kaldırıldı, güncel ve geçerli kontroller tek `tests/test_current_dashboard_and_expert_contract.py` içine taşındı. Net test modülü değişimi: 564 → 560.
- Eski Test Merkezi rotası (`expert-test`) yerine `tests-home`, eski sabit eşikler yerine güncel responsive eşikler kullanılıyor.
- Testlerin yalnızca adlarına bakılarak geniş kapsamlı silme yapılmadı. İmza, onay, SHA, yayın ve kaynak güvenliği testleri korundu.
- Tam Windows regresyonu henüz yeşil değil; r294 öncesi rapor 363 başarısızlık ve 47 hata içeriyordu.

Bu revizyonda eski r225 navigasyon testi güncel dashboard sözleşmesiyle birleştirildi ve eski Otomatik Mod kaynak kontrol beklentisi düzeltildi. Tam Windows regresyonu henüz doğrulanmadı.

### r297 — Kaynak yönetimi geometri testlerinin birleştirilmesi

- `r12`, `r15`, `r16`, `r17`, `r20`, `r22`, `r27` kaynak formu/geometri test dosyaları kaldırıldı.
- Ortak ve benzersiz beklentiler `tests/test_current_expert_source_geometry_contract.py` içine taşındı. Tek tek string parçaları ayrı pytest vakaları olarak sayılmıyor.
- Güncel uygulama seçicisi 2. grid satırında; eski 1. satır beklentisi yenilendi.
- Net test modülü değişimi: **559 → 553 (7 eski dosya silindi, 1 yeni dosya eklendi)**.
- Bu turda Hızlı test 43/43, ilgili birleşik test grubu 29/29 başarılı. Tam Windows/PySide6 regresyonu bu ortamda çalıştırılmadı.

### r298 — kayıt ve imzalama sözleşmesi

Kayıtlı uygulamaların `schema=2` paket kayıtları, hash/kimlik/uygulama deposu
doğrulandıktan sonra imzalama zincirine aktarılır. Kayıt eksikse veya paket
değişmişse işlem durur. MediAsist/RunDows updater manifest etiketi sözleşmede
belirlenmiş büyük-küçük harf biçimini kullanır. Eski imzalı paket içe aktarma
testleri ve tam Windows regresyonu hâlâ giderilmesi gereken işlerdir.
Bu sürümde test modülü silinmedi (553 → 553); doğrulanmamış kapsamı silmek
yerine mevcut beklentiler güncellendi.

### r299 — İmzalı paket içe aktarma (20 Kasım 2026)

- Kayıtlı uygulamanın paket `.receipt.json` dosyasında `schema=2` / `delivery.app_id` kullanılır; dosya özeti bağımsız doğrulanmadan uygulama kimliği kabul edilmez.
- CLI, imzalı paket incelemesinden önce normalize edilmiş ve SHA-256'sı doğrulanmış kaydı okur.
- Bilinen güncelleyici sözleşmesine sahip uygulamaların taslak etiketi mevcut updater biçimiyle eşleşir.
- İki eski doğrudan workflow testi, güvenli ret davranışını ölçen tek teste birleştirildi; üretimde eski rota açılmadı.
- Güncel hedefli test 49/49; Hızlı profil 43/43 geçti. Windows/PySide6 tam regresyonu çalıştırılmadı. Yayın onayı verilmedi.

### r300 — Otomatik yayın hazırlığı ve işlem günlüğü (20 Kasım 2026)

- Yayın hazırlığı grubu r299 kaynağında yeniden çalıştırıldı: **23/23 geçti**; üretim yayın güvenliği kapıları değiştirilmedi.
- İşlem günlüğü ayrıntı/kopyalama görünümü, boş veya eskimiş kaynak inceleme durumunun gerçek işlem kayıtlarını gizlemesini engelliyor. Kayıtlar silinmiyor.
- Yeni başsız regresyon testleri ve Windows/PySide6 üzerinde çalıştırılmak üzere bir Qt arayüz testi eklendi.
- Seçili testler **44/44**, Hızlı profil **43/43** geçti. Tam Windows regresyonu **çalıştırılmadı**; yayın onayı yok.


## r302 test/receipt doğrulama düzeltmeleri
- Testlerdeki uygulama kayıtları opt-in yalıtılmış kayıt defterinden sağlanır; üretimde kayıtsız uygulamaya izin verilmez.
- Paket kanıtı testleri kayıtlı uygulamalar için doğrulanabilir schema=2 kayıt üretir.
- Windows çıktı kanıtı schema=2 kaydından doğrulanıp normalize edilen kimlikle eşleştirilir.
- GitHub Actions içe aktarma testleri yalnızca sahte GitHub API sınırı ve test kaydı kullanır.
- Tarif olmayan Python projelerindeki geçici derleme akışı ve -Version olan/olmayan betikler için mevcut mantık korunur.
- Windows tam regresyonu bu ortamda yürütülemedi; r302 raporundaki tüm sorunlar çözülmüş değildir.


## r302 test/receipt doğrulama düzeltmeleri
- Testlerdeki uygulama kayıtları opt-in yalıtılmış kayıt defterinden sağlanır; üretimde kayıtsız uygulamaya izin verilmez.
- Paket kanıtı testleri kayıtlı uygulamalar için doğrulanabilir schema=2 kayıt üretir.
- Windows çıktı kanıtı schema=2 kaydından doğrulanıp normalize edilen kimlikle eşleştirilir.
- GitHub Actions içe aktarma testleri yalnızca sahte GitHub API sınırı ve test kaydı kullanır.
- Tarif olmayan Python projelerindeki geçici derleme akışı ve -Version olan/olmayan betikler için mevcut mantık korunur.
- Windows tam regresyonu bu ortamda yürütülemedi; r301 raporundaki tüm sorunlar çözülmüş değildir.

## r304 — Gerçek test yüzdesi ve sade işlem günlüğü

- Otomatik ve Uzman Modu ortak test akışında yüzde pytest'in gerçekten tamamladığı/topladığı test adedinden türetilir; geçen/kalan/hata/atlanan ayrı sayılır.
- Normal işlem günlüğü sadece aşamaları gösterir. Ayrıntılı günlüğün **Tümü** filtresinde her pytest satırı ve ham sayaç olayı korunur.
- Test aşamasındaki `%` doğrudan tamamlanan/toplamdan hesaplanır; genel paketleme göstergesindeki ağırlıklı yüzde ile karıştırılmamalıdır.
- PackPilot'ın kendi kaynak testlerinde eski `--maxfail=1` kaldırıldı. Başarısız testler sonrakileri durdurmaz; sonuç başarısızsa derlemeye geçiş kapısı korunur.
- Bu ortamda 28/28 ilgili ve 43/43 Hızlı profil testi geçti. Windows Qt tam regresyonu henüz yapılmadı.


## r304 Test politikası
Uzman ve Otomatik Modlarda derleme öncesi pytest ilk başarısız/hatalı testte durur (`--maxfail=1`); sonraki derleme kapısı kapalı kalır. Test Merkezi bağımsızdır; "Hata olsa da diğer testlere devam et" seçeneği açıkken tam tanılama sürer, kapatılırsa ilk hatada durur. Gerçek test sayaçları ve kompakt aşama günlüğü korunur. Windows tam regresyonu bu ortamda çalıştırılmadı.


### r305: Windows regresyon raporu düzeltmeleri (ara sürüm)

20 Kasım 2026 23:05 tarihli r302 XML raporundaki 139 başarısızlık ve 3 hata,
sonraki r304 kaynağına karşı yeniden incelendi. r305 tam Windows regresyonu
henüz çalıştırılmadı; bu paket **tam regresyon onaylı değildir**.

- `VERSION.txt` semantik uygulama sürümü (`1.3.24`) taşır; `r305` geliştirme
  revizyonu `PACKAGE_INFO.json` içinde bağımsızdır. Yerel paket kimlik denetimi
  artık kendi metadata sözleşmesiyle tutarlıdır.
- Kayıtlı projeler için kayıtsız/eskimiş katalog yolu kapalı kalır; sadece
  doğrulanmış kullanıcı kaydı ile salt-okunur eski kaynak inceleme yardımcıları
  çalışabilir. Derleme/İmza/GitHub onay kapıları gevşetilmedi.
- Windows yeniden paketleme/teslim testleri `schema=2` doğrulanmış kanıtını
  kullanır. Eski `schema=1` izin yolu geri getirilmedi.
- Eski sabit RunDows etiket beklentisi yerine mevcut doğrulanmış sürüm etiketi
  sözleşmesi kullanılır. `-Version` alan/almayan betiklerin derleme davranışı
  değiştirilmedi.
- Qt başlatma smoke testi ağ kontrol işçilerini oluşturmaz; Qt nesnesini
  çalışan `QThread` varken yok etmek yerine normal kapanış kapısını sınırlandırılmış
  biçimde bekler. Bunun Windows doğrulaması hâlâ gereklidir.
- Standart günlükte aşamalar; ayrıntılarda test sonuçları, gerçek test yüzdesi
  ve Uzman/Otomatik derleme öncesinde **ilk hatada dur** politikası korunur.

Hedefli testlerde 176/176, eklenen r305 koruma testlerinde 4/4 ve hızlı
profilde 43/43 geçmiştir (ayrı çalıştırmalar). Windows/PySide6
çalıştırması ve kalan eski uçtan uca testler için kesin başarı iddiası yoktur.


### r306 geliştirme notu
Windows r305 regresyonu 79 FAILED / 3 ERROR bildirdi. Bu revizyon güvenli kayıt-fixture ve açıklayıcı test etiketi uyuşmazlıklarından bir kısmını giderir; tam Windows regresyon sertifikası değildir.

- r306 kaynak görsel fixture: `.png` içeriği `.png` uzantısıyla eşleşir; güvenlik doğrulaması değiştirilmemiştir.

- r306 kaynak görsel fixture: `.png` içeriği `.png` uzantısıyla eşleşir; güvenlik doğrulaması değiştirilmemiştir.

### r307 — Regresyon iyileştirme çalışma kopyası (henüz tamamlanmadı)

r305 Windows raporundaki 82 başarısız/hatalı sonuç için `REGRESYON_R305_ACIK_TESTLER.tsv` envanteri eklendi. Güncel ortak kayıt sözleşmesine göre test hazırlığı, kaynak sürümünün yayın etiketinden ayrılması, asenkron kaynak inceleme ve ilk hatada durma davranışı için sınırlı test düzeltmeleri yapıldı. 45 seçili headless test geçti. Windows Qt ve tam regresyon çalıştırılamadı. Bu paket **yayın yetkisi vermez**, bütün hata testlerinin çözüldüğü anlamına gelmez.


### r308 — Windows regresyon güvenlik ve test güncellemesi

Tarihî Windows derleme testlerine `--maxfail=1` eklendi; yönetilen kayıt, sahte EXE/schema=2, kapatılan eski workflow, izolasyon ve görsel geri bildirim testleri güncellendi. Ayrıntılar `docs/GELISTIRME_GECMISI.md` içindedir. Tam Windows regresyon **henüz geçmedi/doğrulanmadı**.


## r310 doğrulama notu
Kaynak seçim ve geçmiş arayüz sözleşmeleri için seçili 95 başsız test geçti. Windows Qt ve tam regresyon onaylanmadı; rapor: `docs/GELISTIRME_GECMISI.md`.


## r311 ara düzeltme
Son Windows seçili regresyonu (42 test: 26 geçti, 16 başarısız) için `docs/GELISTIRME_GECMISI.md` dosyasına bakın. Windows tam doğrulaması yoktur.


## r312 regresyon düzeltmesi

Yeni r312 Windows test betikleri ve ayrıntılı açık-test raporu için `docs/GELISTIRME_GECMISI.md` dosyasına bakın. Windows tam regresyon onayı verilmedi.

### r313 — son üç Windows regresyonu
Üç Qt testinin yalıtılmış başlatma, doğrulanmamış kaynaktaki güvenli buton ve PR ön inceleme yönlendirme beklentileri güncellendi. `Test-Tam-Regresyon.ps1` çalıştırılmalıdır; tam regresyon onayı yoktur.

- r314: Son 2 Windows Qt regresyonu için izole UI kaynağı incelemesi ve açık kayıtlı uygulama seçimi kontrolleri. Ayrıntı: `docs/GELISTIRME_GECMISI.md`.


## r316 Merkezi GitHub yayın deposu
Ayrıntılar: docs/GELISTIRME_GECMISI.md. GitHub ID seçimi Geliştirici Profili üzerinden yapılır. Tam Windows regresyonu ve yayın onayı yapılmadı.


## r317 Ortak app_id kimligi
Ayrintilar `docs/GELISTIRME_GECMISI.md` dosyasinda. Eski kayit ID'leri korunur; derleme, imza ve yayin hazirliginda dogrulanmis kaynak `app_id` eslemesi kullanilir. Windows tam regresyonu ve yayin dogrulamasi henuz tamamlanmadi.


## r319 yayın kimliği ve güvenli depo geçişi
Ortak App ID, PackPilot yeni manifest adları ve eski kurulum uyum denetimleri: `docs/GELISTIRME_GECMISI.md`. Windows: `Test-Tam-Regresyon.ps1`. Tam regresyon ve yayın kanıtı henüz yoktur.

## r386 — İmzalı ikili yama adayı
Detaylar: `docs/GELISTIRME_GECMISI.md`. Windows EXE/DLL kurulumu ve yayın yetkisi hâlâ kapalıdır.

## r388 — Kalıcı çevrimdışı ikili yama kurtarma

`self_binary_patch_recovery.py` ve `tools/offline_patch_transaction.py`, yalnızca bağımsız kopyalarda kalıcı günlük ve kesinti sonrası geri alma provası yapar. Gerçek uygulama güncelleme yetkisi yoktur. Ayrıntılar: `docs/GELISTIRME_GECMISI.md`.


## r389 — Ayrı süreç kesintisi ve çevrimdışı kurtarma

Test: `Test-Ikili-Yama-Kesinti-r389.ps1`. Rapor: `docs/GELISTIRME_GECMISI.md`. Yalnızca yalıtılmış prova; canlı kurulum yetkisi kapalıdır.

## r390 Windows Yama Ön Kontrolü

Salt okunur işlem kimliği, kapanış, imzalı temel ve kilit denetimi: `docs/GELISTIRME_GECMISI.md`. Canlı kurulum kapalıdır.

## r391 — Tek kurtarma işlemi kilidi

Çevrimdışı ikili yama provası eşzamanlı kurtarma girişimlerini işletim sistemi kilidiyle reddeder; zorla sonlandırılan işlemin kilidi otomatik bırakılır. Windows hedefli test: `Test-Ikili-Yama-Kurtarma-Kilidi-r391.ps1`. Ayrıntılar: `docs/GELISTIRME_GECMISI.md`. Canlı PackPilot kurulum yetkisi kapalıdır.

## r392 — Windows tam regresyonu ilk düzeltmeler

2026-11-22 Windows tam koşusunda 4059 test toplandı; 1063 geçti, 10 başarısız, daha sonra Qt kaynak sürümü istemi takılıp watchdog çalışmayı durdurdu. İlk hata düzeltmeleri ve Windows hedefli yeniden koşu: `docs/GELISTIRME_GECMISI.md`, `Test-Tam-Regresyon.ps1`. Tam regresyon henüz onaylanmadı.


## r395 — Önceki imzalı GitHub Releases yayını keşfi

Salt okunur `previous_packpilot_release.py` ve `tools/discover_previous_packpilot_release.py` eklendi. Yalnızca yayımlanmış eski PackPilot Setup/manifest/imza indirilip doğrulanır; kaynak deposu okunmaz. Gerçek yama üretimi ve kurulumu yetkili değil. Ayrıntılar `docs/GELISTIRME_GECMISI.md`.


## r396 — İmzalı kurulum dosya envanteri

`packpilot_file_inventory.py` / `tools/build_packpilot_signed_inventory.py` ile Setup EXE'ye SHA-256 üzerinden bağlanan Ed25519 imzalı yan envanter oluşturulur. Kurulum/yayın yetkisi yoktur. Ayrıntılar `docs/GELISTIRME_GECMISI.md`.

## r398 — Harici yama süreci (izole test)

`external_binary_patch_worker.py` imzalı ikili yama adayını ayrı süreçte, yalnızca bağımsız prova kopyasında çalıştırır ve geri alır. Gerçek kurulum kapalıdır. Ayrıntılar: `docs/GELISTIRME_GECMISI.md`.

## r400 — İmzalı ikili Yama EXE (doğrulama-only)
`tools/build_binary_patch_exe.py` ile Windows üzerinde r397 imzalı ikili yama adayını PyInstaller/Authenticode imzalı çift tıklanabilir EXE’ye gömme. Kurulum kapalı; ayrıntı: `docs/GELISTIRME_GECMISI.md`.

## r408 Güvenli canlı kurulum hazırlığı
İmzalı yama adayına bağlı bağımsız Ed25519 izin belgesi ve Windows kabul kapısı eklendi. **Kurulum yapan Yama EXE henüz yoktur.** Ayrıntılar `docs/GELISTIRME_GECMISI.md`.

## r410 — Canlı test ayrıntı günlüğü
Test komutları anlık iletilir; pytest test adları görünür. Detaylar: `docs/GELISTIRME_GECMISI.md`.

## r412 günlük görünümü

Ölçülen kaynak/test/derleme alt işlem yüzdeleri, 1–5 aşamada kaydırmasız satır görünümü ve genişletilmiş Ayrıntılı Günlük. Windows testi: `Test-Tam-Regresyon.ps1`. Ayrıntılar `docs/GELISTIRME_GECMISI.md`.

## r413 — Canlı günlük performansı
Satır sırası korunarak gerçek GUI alt süreç çıktıları 64 satır / 75 ms sınırıyla toplu Qt sinyalleri üzerinden aktarılır. Bkz. `docs/GELISTIRME_GECMISI.md`.

## r414 — Ölçülen test/dosya ilerlemesi
Yerel test çalıştırıcısı çıktısında dosya bazlı gerçek ilerleme; pytest için dosya ve vaka sayaçları. Ayrıntılar: `docs/GELISTIRME_GECMISI.md`.

## r415 — Windows tam regresyonundaki 19 hatanın hedefli düzeltmeleri
Windows r413 tam regresyonunda 19 başarısız test için kod, test izolasyonu ve güncel davranış kontrolleri düzenlendi. r414 dosya/test yüzdeleri ve toplu log sistemi korundu. Önce `Test-Tam-Regresyon.ps1`, sonra `Test-Tam-Regresyon.ps1 -Suite Full` çalıştırın. Ayrıntılar `docs/GELISTIRME_GECMISI.md`.


r417: Ortak test yürütücüsü, canlı aktif alt işlem bilgisi ve r415 tek Windows regresyon hatası. Ayrıntılar: docs/GELISTIRME_GECMISI.md

## r426 — Alt klasörlerde proje test keşfi
Tanınan proje test sözleşmeleri ve doğrulanmış Python unittest girişleri installer/scripts/tools/dev/ci ve tanımlı alt dizinlerden de bulunur. Ayrıntılar: `docs/GELISTIRME_GECMISI.md`.

## r429 Test keşfi

İç içe Python test klasörleri, karma Python+Node seçimleri, alt klasör bağımlılıkları ve tanınmayan Windows tam test başlatıcıları için güvenli engelleme eklendi. Ayrıntılar: `docs/GELISTIRME_GECMISI.md`. Tam Windows kabul testi bekleniyor.


## r430 — Güvenli çoklu test zinciri ve ortam ayrımı

Proje içindeki basit Windows tam-test başlatıcıları statik çözümlenebilir; bağımsız Python bileşenlerinin venv ortamları ayrılır; kilitli npm/pnpm/yarn workspaces ve ayrı pnpm/yarn/bun alt projeleri test/typecheck/build aşamalarıyla doğrulanır. Desteklenmeyen dinamik betikler için `packpilot-tests.json` gerekir. Geliştirme adayıdır; ayrıntılar `docs/GELISTIRME_GECMISI.md`.

## r433 Yerel wheel ve deneysel bağımlılık kurtarma

Özel Python wheel sürümlerini keşfetme, transitive pin uyarlamasını yalnız geçici test wheel kopyasında deneme ve deneysel sonuçlarda otomatik yayın engeli: `docs/GELISTIRME_GECMISI.md`.

## r435: Test öncesinde doğrulanmış özel Python paketleri

Özel `.whl` dosyaları kaynak kopyalama sırasında korunur ve test sanal ortamına ad/sürüm doğrulamasından sonra **doğrudan yerel dosya yoluyla** kurulur. Kaynak arşivinden wheel üretimi için `packpilot-test-wheels.json` ve gerçek SHA-256 gereklidir. Ayrıntılar: `docs/GELISTIRME_GECMISI.md`. Bu yol genel Python projeleri içindir, tek uygulamaya sabit değildir.

## Genel test keşfi

Test motoru uygulama adına özel bir istisna içermez. Bu projenin testi `packpilot-tests.json` sözleşmesinde bildirilir; diğer projeler de aynı sözleşmeyi kullanabilir. Ayrıntılar: `docs/GENEL_TEST_SOZLESMESI_R440.md`.

Test sözleşmesinde `app` isteğe bağlı bir görünen addır; gerçek uygulama kimliğinin yerine geçmez. Ayrıntılar: `docs/GENEL_TEST_SOZLESMESI_R440.md`.

## Son kaynak düzeltmesi — taslak PR günlüğü ve temizlik

Kaynak Gönderimi fark incelemesi dört doğrulama adımını korur. Taslak PR
oluşturma ise önceki inceleme kontrollerini güvenlik için tekrar yaparken
üç ayrı günlük satırı gösterir: ön inceleme kanıtlarını yeniden doğrulama,
izole PR dalı hazırlama/gönderme ve taslak PR bağlantısını doğrulama.
Günlük farklı işlemlerin satırlarını birbirine taşımamalıdır. Temizlik
ayrıntıları `docs/KAYNAK_TEMIZLIGI_VE_TEST_DOGRULAMA.md` içindedir.
