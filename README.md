# Package Pilotage — 1.3.2

**Koddan pakete, kontrollü yayına.**

Yerel veya GitHub kaynağını doğrulama, test, paketleme, bütünlük denetimi ve kontrollü GitHub taslağı hazırlama uygulaması. Otomatik ve Manuel Mod birlikte korunur.

## Başlatma

Windows x64, tercihen Python 3.12/3.13 (3.14 için paketleme ortamı ayrıca doğrulanmalıdır). Bu teslim kaynak sürümdür; bağımsız kurulum EXE’si değildir.

```powershell
python -m pip install -r requirements.txt
python main.py
```

Bağımlılıklar kurulduktan sonra `Package-Pilotage.bat` veya mevcut `Baslat.bat` ile de açılır.

## Yerelden GitHub’a

1. Projeyi seçin, **Bilgisayarımdan** kaynağına geçin ve ana dosyayı seçin.
2. Beklenen sürümü girin; **Derle ve GitHub’a yükle** kartını kullanın.
3. Hedef depo ve işlem kapsamını gösteren açık onayı inceleyin.
4. Test ve yeni paket doğrulaması başarılıysa dosyalar GitHub’da TEST aday taslağına yüklenir ve yeniden indirilerek doğrulanır.

Kaynak kodunu göndermek için ayrı **Yerel değişiklikler için GitHub taslak PR oluştur** işlemi vardır. Paket yüklemesi kaynak kodunu veya `.env` dosyasını göndermez. Eksik yükleme yeniden derlemeden tamamlanabilir; farklı dosyanın üzerine yazılmaz.

Bu taslak **imzasız TEST adayıdır**; normal güncelleyici yayını değildir. Mevcut imza politikası, bağımsız Windows kabul kanıtı ve dosyalara bağlı açık onay isteyen son yayın kapıları korunur. Doğrulanmamış proje tarifleri çalıştırılmaz. Gerekli Node/Python/Inno araçları eksikse işlem durur.

## Kanıtlar ve görünüm

- [Yeni akış, güvenlik sınırları ve logo istemi](docs/PACKAGE_PILOTAGE.md)
- [Buton ve backend envanteri](docs/UI_AUDIT_INVENTORY.md)
- Önceki kullanıcı Windows günlüğünde **1109 test ve 8 alt test başarılı**; 1.1.2 paketinde yerel hedefli **36 test başarılı**. Tam Windows doğrulaması bekleniyor.
- [Birleştirilmiş tarihî notlar](docs/GECMIS_NOTLAR_BIRLESIK.md)

Bu geliştirmede gerçek GitHub hesabına yükleme/yayın veya gerçek Windows kurulum/yükseltme yapılmadı. Ağ işlemleri denetimli sahte uzak uçlarla; eklenti ZIP üretimi gerçek dosyalarla, Windows PE kontrolleri sentetik adayla sınandı. `Test-Windows.ps1` tüm kaynak testlerini ve Qt denetimlerini kullanıcı kuyruğundan izole çalıştırır.

Yeni ad, mevcut `.paketleme-merkezi.json`, imza anahtarları, kuyruk ve geçmiş yollarını değiştirmez.

## 1.1.2 — İşlem günlüğü ve Windows EXE düzeltmesi

- Aşamalar tek, küçük İşlem Günlüğü alanında; üstteki ikinci renkli liste kaldırıldı.
- Sürekli kayan belirsiz mavi çubuk yerine doğrulanmış **tamamlanan aşama oranı** gösterilir. Bu yüzde derleme süresinin yüzdesi değildir.
- Hatalı EXE aşamasında PyInstaller'ın proje `workflow.py` dosyasını üçüncü taraf `workflow` paketi sanması nedeniyle metadata hook çakışması giderildi.
- Tarihî notlar `docs/GECMIS_NOTLAR_BIRLESIK.md` içine taşındı. Kullanılan testler **silinmedi**.
- Windows EXE üretimi ve tüm PySide6 UI testleri Windows üzerinde tekrar doğrulanmalıdır.

### Kontrol

```powershell
py -3 -m pip install -r requirements.txt
py -3 -m pytest -q
py -3 main.py
```

Bir işlemin çıkış kodu sıfır değilse veya EXE doğrulanmadıysa başarı/yayın varsayılmaz.


## 1.1.9 — Ortak paket doğrulama ve son İşlem Günlüğü

- Otomatik Modda günlük varsayılan olarak kompakt tutulur; başarılı aşamalar yeşil işaretle görünür. **Ayrıntılı günlük** ana işlem alanının kendi içinde açılır, ayrı pencere açmaz. **Kopyala** tüm teknik kaydı kopyalar.
- Yüzde ve sabit mavi çubuk günlük panelinin en alt satırındadır. `2/5 aşama tamamlandı` gibi durum metni ana pencerenin alt durum çubuğundadır. Yüzde, **tamamlanmış aşama yüzdesidir**; gerçek derleme ilerlemesi değildir.
- `candidate_validation.py` Python, Electron, Node/Next.js ve .NET çıktıları için ortak salt-okunur doğrulama yapar. **Gerçek Windows kurulum dosyası Next.js web çıktısından kendiliğinden oluşmaz**; uygun masaüstü/kurulum profili ayrıca gerekir.
- Windows dışı platformda yapılan kontroller gerçek Windows EXE / Setup üretiminin veya Qt arayüz davranışının kanıtı değildir.
- Eski sürüm notları `docs/SURUM_DUZELTMELERI_1_1_4_1_1_9.md` içinde birleştirildi.

### Kaynak / çıktı doğrulaması (isteğe bağlı, salt okunur)

```powershell
py -3 candidate_validation.py python "C:\paketler\Uygulama.exe"
py -3 candidate_validation.py electron "C:\paketler\electron-dist"
py -3 candidate_validation.py nextjs "C:\proje\.next"
py -3 candidate_validation.py dotnet "C:\proje\publish"
```

Bu komutlar hiçbir dosyayı çalıştırmaz, yüklemez veya yayımlamaz. Doğrulanmış aday için SHA-256 envanteri üretir.

## 1.2.0: Güvenli durdurma ve kapatma

İşlem Günlüğü satırındaki durdurma, kooperatif iptal, onaylı süreç ağacı sonlandırma ve kapanış davranışı için `SURUM_1_2_0_ISLEM_DURDURMA.md` belgesine bakın.

- [1.2.1 kompakt ilerleme düzeni](SURUM_1_2_1_KOMPAKT_ILERELEME.md)

- [1.2.3 Ayarlar test kapsamı düzeltmesi](SURUM_1_2_3_AYARLAR_TEST_DUZELTMESI.md)


## 1.2.5 Evrensel kaynak ön kontrolü

Ayrıntılar: [EVRENSEL_KAYNAK_KONTROLU.md](EVRENSEL_KAYNAK_KONTROLU.md). Bu yeni katman kaynak tanır, otomatik olarak tüm teknolojileri paketlemez.


### 1.2.6: Çalışma bileşeni adaptörleri
Python, Electron, Next.js ve .NET için çıktı/kaynak kontrolleri eklenmiştir. Kapsam ve sınırlamalar: `EVRENSEL_CALISMA_BILESENLERI.md`. Doğrulama, uygulamanın kurulumdan sonra açıldığını ispatlamaz.

## Python EXE açılış kontrolü

Proje köküne `pilotage-launch-check.json` ekleyerek paketlenen EXE için bir
açılış kontrolü tanımlayabilirsiniz.

```json
{"args": ["--smoke-test"], "timeout_seconds": 30, "expected_exit_code": 0}
```

Uygulama bu argümanlarla açılış işlemlerini sınayıp kendiliğinden kapanmalıdır.
Örneğin bir masaüstü uygulaması ana pencereyi oluşturup açılış hatası yoksa
başarı koduyla çıkabilir. Süre aşımı veya beklenmeyen çıkış kodu paket
doğrulamasını durdurur. Açılış kontrolünün sonucu paket kaydına yazılır.
Proje tanım sağlamazsa genel Python EXE açılışı doğrulanmamış olarak gösterilir.

## Temiz Windows kurulum ve yükseltme planı

Windows Test Merkezi'ndeki komut planını temiz bir Windows oturumunda kullanın.
Kurucu, kurulu uygulama ve kaldırıcı için mutlak yolları yazın. Kurulum adımı,
sonraki adımda açılacak EXE'nin beklenen SHA-256 değerini dosya doğrulaması
olarak içermelidir. EXE kurulumdan önce mevcut olmasa da plan doğrulanır.
Test Merkezi, dosya özetini çalıştırmadan hemen önce yeniden denetler.

Yükseltme planında önceki sürümü ayrı test konumuna kurun. Yükseltme adımında
yeni EXE'nin SHA-256 değerini ve bir test verisinin değişmediğini doğrulayın.
Kaldırma adımında kurulu EXE için yokluk kontrolü ekleyin. Uygulamanın açılış
komutu test sonrasında kendi kendine kapanmalıdır. Çalıştırma kaydı, gözlemleri
ve komut sonuçlarını saklar. Bağımsız kabul kanıtı veya yayın yetkisi vermez.

### Proje belgelerinden davranış testi

Paketleme, `tests` klasöründeki pytest testlerini, Python giriş dosyası ve
proje kökündeki Python modüllerinin doctest örneklerini tarar. README.md
içindeki `pycon` blokları da geçici bir teste çevrilir. Örneğin:

```pycon
>>> len("pilotage")
8
```

Seçilen kaynaklar işlem günlüğünde ve paket kaydındaki `project_test_plan`
alanında görünür. Bir beklenti yazılmamışsa uygulama sonucu kendiliğinden
uydurmaz.

### Yazılı beklentilerden test üretme

Proje köküne `pilotage-behavior.json` ekleyerek Python işlevleri için
girdileri ve beklenen JSON çıktısını tanımlayabilirsiniz.

```json
{"cases":[{"name":"iki kat","module":"helpers","function":"double","args":[4],"expected":8}]}
```

Bu örnek, kökteki `helpers.py` dosyasında `double(4)` çağrısını sınar.
Package Pilotage en fazla 32 senaryoyu geçici bir Python testine dönüştürür.
Git ile değiştiği görülen modüllerin senaryolarını önce çalıştırır.
Başarısız senaryolar günlüğe ve proje testi sonucuna yansır.

### .NET ve C++ EXE açılış kontrolü

Aynı `pilotage-launch-check.json` biçimi genel .NET ve C++ Windows tariflerinde
de kullanılabilir. Çıktı kökünde tek bir uygulama EXE’si varsa açılış kontrolü
bu dosyayı çalıştırır. Kontrol geçerse ve çıktı dosyaları değişmemişse
taşınabilir ZIP veya Setup.exe hazırlanır. Electron kurucuları bu adımda
çalıştırılmaz.

### PySide6 pencere davranışı

Bir davranış senaryosunda `qt: true` kullanıldığında işlev bir QWidget
döndürmelidir. Package Pilotage pencereyi ekran dışında açar ve görünürlüğü,
başlığı ve belirtilen QLabel öğelerinin metnini kontrol eder. Etiketler
`objectName` değerleriyle bulunur.

```json
{"cases":[{"name":"ana pencere","module":"main","function":"create_window","args":[],"qt":true,"expected":{"title":"Ana pencere","labels":{"status":"Hazır"}}}]}
```

Başlangıçta `importlib.import_module()` ile doğrudan yüklenen modülün adı sabit
metinlerden veya çözümlenebilir değişkenlerden oluşuyorsa paketlemeye eklenir.
Çözümlenemeyen doğrudan çağrıların dosyası ve satırı günlüğe yazılır.

Proje davranış dosyası yoksa Package Pilotage, kökteki Python giriş dosyasında
`create_`, `build_` veya `make_` ile başlayan, argümansız ve dönüş türü doğrudan
PySide6 QWidget, QMainWindow veya QDialog olarak belirtilmiş işlevleri arar.
Bunlardan pencere oluşturma ve görünürlük testi üretir. Başlık ve metin
kontrolleri için yazılı beklenti gerekir.

PySide6 senaryosunda isteğe bağlı `click` alanı bir QPushButton öğesinin
`objectName` değeridir. Test görünür ve etkin düğmeye tıklar, Qt olaylarını
işler ve ardından beklenen pencere başlığını ve etiket metinlerini kontrol eder.

Çok adımlı PySide6 senaryoları için tek `click` alanı yerine `actions` listesi
kullanılabilir. Örneğin `[{"input":"message","text":"İşlem hazır"},{"click":"start"}]`
önce QLineEdit alanına metin girer, sonra düğmeye tıklar. `expected` alanı
son adım tamamlandığında kontrol edilir.

## Manuel iş akışı ve çalışma klasörü temizliği

Manuel Mod adımları çalışma alanının üstünde bulunur. Dar pencerede düğmeler
tam metinleriyle alt satırlara geçer. Diğer sayfalarda bu şerit gizlenir.

Süreli test komutları kendi süreç grubunda çalışır. Windows üzerinde mümkün
olduğunda alt süreçler bir Job Object ile birlikte kapatılır. Süre aşımı ve
normal test bitişi için alt süreç kapanışı kontrol edilmiştir. Çalışma klasörü
silme işlemi kısa beklemelerle yeniden denenir. Silme tamamlanırsa işlem
günlüğüne WORKSPACE_CLEANUP=completed yazılır. Harici bir süreç dosyayı açık
tutarsa temizlik hatası ayrıca bildirilir ve doğrulanmış paketin sonucu korunur.

Package Pilotage kendi testlerini yalıtılmış Windows test çalıştırıcısıyla
çalıştırır. Bu büyük takımın süre sınırı 15 dakikadır. Ayrıntılı günlük son
çalıştırılan testin adını gösterir.
