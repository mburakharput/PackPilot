# Package Pilotage

**Koddan pakete, kontrollü yayına.**

Bu sürüm, kullanıcının belirttiği Paketleme Merkezi 1.0.1 kaynak görüntüsü üzerine uygulanmıştır. Yeni ad ve görünüm mevcut `.paketleme-merkezi.json`, imza ayarları, kuyruk, geçmiş ve iş sahipliği dosyalarını taşımaz veya sıfırlamaz.

## Yerel projeyi derleyip GitHub'a gönderme

1. Uygulamayı/projeyi seçin ve **Bilgisayarımdan** kaynağına geçin.
2. Projenin ana dosyasını seçin; beklenen sürümü girin.
3. **Derle ve GitHub'a yükle** kartını kullanın. Kaynak, hedef depo ve yüklenecek dosya türlerini gösteren açık onayı inceleyin.
4. Kaynakların güvenli kopyası alınır; proje kimliği/sürümü ve dosya özetleri doğrulanır. Mevcut test tarifi çalışır; test başarısızsa paketleme başlamaz.
5. Doğrulanmış proje tarifiyle yeni paket oluşturulur. Windows çıktısında beklenen uygulama/sürüm adı, yenilik ve PE yapısı; eklentide ZIP/manifest doğrulanır. Kaynak girdilerinin değişmemiş olması yeniden denetlenir.
6. Paket, paket makbuzu ve test/kaynak özeti GitHub'da **draft + prerelease TEST adayı** olarak yüklenir. Dosyalar yeniden indirilerek tek tek SHA-256 ile karşılaştırılır.

Kaynak kodu veya `.env` dosyası bu paket yüklemesine dahil değildir. **Yerel değişiklikler için GitHub taslak PR oluştur** ayrı kaynak kodu gönderme işlemidir. Bu işlem main dalına zorla yazmaz veya PR'ı otomatik birleştirmez; anahtar ve bilinen gizli dosyalar gönderilmez. Origin artık benzer metin içerme ile değil, tam GitHub depo kimliğiyle eşleştirilir.

## Başarısız yükleme ve temizlik

- **Seçili yerel adayın yüklemesini tekrar dene**: Aynı kaynak ve paket özetlerini yeniden denetler. Yeniden derleme yapmadan yalnız eksik dosyaları yükler. Mevcut dosya farklıysa üzerine yazmaz; başka hesaba ait taslağı kullanmaz.
- **Yüklenen adayın geçici kaynak kopyasını temizle**: Güncel GitHub dosyalarını tekrar indirir ve doğrular. Yalnız sahipliği doğrulanmış `Jobs/job-.../source` silinir; özgün proje, yerel paket, işlem durumu ve kanıtlar kalır. Bağlantı, anahtar veya `.env` bulunan kopya silinmez. Temizlikten sonra aynı işi tekrar derlemek için kaynak yeniden hazırlanmalıdır.
- İptal, çalışan yerel aşama bittikten sonra uygulanır. GitHub yüklemesi başladıktan sonra uzak bütünlük denetiminin bitmesi beklenir. Kısmi veya başarısız işler yayın başarısı sayılmaz.

## Taslak ile son yayın arasındaki sınır

Yerel paket taslağı açıkça **imzasız TEST adayıdır**. Etiketi normal updater sürüm etiketinden ayrıdır (`...-candidate-...`). Yerel kaynak özeti, GitHub'da var olmayan bir commit gibi sunulmaz. Kaynak/test/derleme ve uzak dosya doğrulaması birbirine bağlı kayıtlarla tutulur.

Bu aday, güncelleyiciye otomatik dağıtılmaz ve uygulama tarafından son yayına dönüştürülmez. Doğrulanmış updater sözleşmesi, kayıtlı güven anahtarı, bağımsız Windows kabul kanıtı ve dosyalara/hedefe bağlı açık onay isteyen mevcut son yayın akışı korunur. Desteklenmeyen tarif veya güven politikası tahmin edilmez. İmzalı resmî sürüm hazırlığı için GitHub kaynağını kullanan mevcut güvenli zincir ve ayrı kaynak PR akışı da yerindedir.

## Görsel kimlik

- Ad: **Package Pilotage**, kullanıcı tarafından seçildi.
- Logo: Paket yüzeylerinden oluşan **P**, ilerlemeyi gösteren rota ve altın renkli yön oku.
- Renkler: kobalt, turkuaz ve küçük bir altın vurgu; açık ve koyu tema.
- Özgün vektör simgeler: `assets/icons` altında 38 SVG; çizimler `visual_identity.py` içinde de bulunur.
- Proje simgeleri: bilgisayar, kalkan, sağlık, kitap, video, müzik, rota, sahne, harita ve eğitim sembolleri. Bunlar proje türünü anlatan özgün temsili simgelerdir; kullanıcı tarafından seçilmiş gerçek proje logosu varsa korunur.
- GitHub marka işareti mevcut lisanslı gömülü varlıklarından kullanılır.
- Logo PNG: `assets/package-pilotage-logo.png`; Windows simgesi: `assets/package-pilotage.ico`.
- Gerçek Qt ekran görüntüleri: `docs/package-pilotage-preview`.

Logo, yerleşik **image_gen** aracıyla üretildi; CLI/API anahtarı kullanılmadı. Proje içinde kaydedilen seçili PNG'nin üretim istemi:

> Use case: logo-brand. Create a single original production app icon symbol for Pilotage, a precise desktop control center for turning source code into tested software packages and controlled releases. Symbol only, NO text, NO lettering or wordmark, NO presentation mockup. Abstract geometric P made from a folded package frame and a single curved navigation trajectory ending in a small arrow, recognizable as one coherent mark, not airplane clipart, not a compass rose. Three broad clean facets. Deep cobalt #2563EB, bright turquoise #2DD4BF, small warm gold #FBBF24 navigation point. Flat solid vector-like shapes, smooth exact edges, no textures, gradients, glow, drop shadows or tiny details. Transparent background. Square canvas, complete mark with 15% safe empty margin all sides, legible at 24px. Memorable professional developer tool identity. Do not resemble an existing GitHub, Dropbox, Docker or Microsoft mark.

## Doğrulama ve gerçek işlem sınırı

`pilotage-core.xml`: gerçek yerel kopya ve eklenti ZIP üretimi; sentetik Windows PE; GitHub API yerine denetimli sahte uzak uçla yükleme, tekrar indirme, yarım yükleme, kaynak/paket/uzak dosya bozulması, yetkisiz hedef, yabancı taslak ve temizleme saldırı senaryoları. Bu testler sırasında gerçek GitHub hesabına dosya yüklenmedi veya yayın yapılmadı.

`pilotage-final-tests.xml` ve `.txt`: **1161 başarılı, 0 başarısız, 21 atlanan**, ayrıca **8 başarılı alt test**. Son simge yenilemesi sonrasında ayrıca **28 arayüz/koruma testi** geçti. İmza/güncelleme kanıtı uydurulmaz; gerçek proje başına Windows derleme, kurulum ve yükseltme kabulü ayrı yapılmalıdır. Gerekli Node/Python/Inno araçları ve proje bağımlılıkları eksikse işlem durur. Bu teslim kaynak sürümdür; bağımsız kurulum EXE'si değildir.

Taslak erişimi, pending tag destekleyen [GitHub CLI release view](https://cli.github.com/manual/gh_release_view) üzerinden yapılır. [GitHub REST release-by-tag](https://docs.github.com/en/rest/releases/releases#get-a-release-by-tag-name) yayımlanmış sürüm içindir; bulunamayan taslak, kimlik doğrulama hatasıyla karıştırılmaz. Eksik sürüm sonucundan önce depoya erişim ayrıca doğrulanır.
