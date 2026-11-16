# PackPilot 1.3.24 · r149

PackPilot, Windows uygulamalarını ve web arşivlerini kaynak kodundan hazırlar. Uzman Modu aşamaları ayrı ayrı gösterir. Otomatik Mod tek işlemle aynı kaynak kontrolünü, kayıtlı paket ayarlarından kurulum betiği üretimini, testleri, derlemeyi ve paket doğrulamasını sırayla çalıştırır. Kayıtlı yayın hedefi ve imza güveni uygun olduğunda GitHub taslağı için onay ister. Herkese açık yayın için imzalı bağımsız Windows testi ve son yayın onayı gerekir. Testi atlamayı seçerseniz PackPilot o pakete özel ayrı onay ister ve sonucu yayın kaydına yazar.

## Kaynaktan başlatma

Windows 11 üzerinde bir Python sanal ortamı kullanın. Çalışma zamanı, derleme ve test bağımlılıkları ayrı listelenir.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv\Scripts\python.exe main.py
```

Yalnız uygulamayı başlatacaksanız `requirements.txt`, derleme de yapacaksanız `requirements-build.txt` yeterlidir. Windows kurucusu için Inno Setup 6 gerekir.

Bilgisayarda birden çok Python varsa **Ayarlar → Gerekli Araçlar → Derleme Python’unu seç** yoluyla kullanılacak ortamı belirleyin.

## PackPilot'u paketleme

1. Uzman Modu'nda PackPilot kaynak klasörünü veya kaynak ZIP'ini seçin. Kaynağı kontrol edin ve Proje Yapılandırması'nı doğrulayın.
2. **Paket Yapılandırması** adımında hedef sürümü, görünen adı, yayıncıyı, Setup adını ve diğer kurulum tercihlerini seçin. Otomatik EXE adı, örneğin `PackPilot-1.3.24-64bit.exe` biçiminde gösterilir. Varsayılan simge PackPilot'un özgün simgesidir.
3. **Kaydet ve doğrula** seçilen değerleri bir Inno ayar betiğine yazar. Test Merkezi'nde kaynak testlerini çalıştırın.
4. Derleme Merkezi'nde Windows Setup üretin. PackPilot, özgün `build-windows.ps1` betiğini `-Version` ile çağırır. Betik yalnız `dist\PackPilot.exe` üretir. Kurulum betiğini PackPilot onaylı ayarlardan hazırlar ve Inno Setup ile derler.

PackPilot'un kendi Windows yayınında Setup adı `PackPilot-<sürüm>-64bit.exe` biçimindedir. Güncelleyici GitHub'da bu adı ve aynı dosyayı gösteren imzalı manifesti doğrular.

## Özel depoya kaynak gönderme

**Yayın Merkezi → Kaynak Gönderimi** bölümünden bir klasör veya ZIP seçin. ZIP'i açıp kaynak dosyalarını depoya aktarabilir veya ZIP'in kendisini `archives/` klasörüne tek arşiv olarak ekleyebilirsiniz. Ön incelemeden sonra onay verirseniz PackPilot seçili özel depoda taslak PR açar.

Yalnız uygulama EXE'sini üretmek için etkin derleme ortamında şu komutu çalıştırın:

```powershell
.\build-windows.ps1 -Version 1.3.24 -PythonPath .\.venv\Scripts\python.exe
```

Betiğin başlangıcında `dist` klasörünün bulunmaması gerekir. Hedef sürüm, EXE'nin Windows ürün sürümüne ve uygulamanın açılışta okuduğu sürüm dosyasına yazılır.

Yerel kurucunun adı Paket Yapılandırması'ndan gelir. Mevcut güncelleyiciye yönelik yayın hazırlanırken onaylı x64 paketin kopyası, güncelleyicinin beklediği kanonik ada alınır. İmza ve yayın işlemleri ayrı aşamalardır.

## Başka projeler için Windows derleme sözleşmesi

Proje kökünde veya `installer\` altında bulunan `build-windows.ps1` betiği `-Version` parametresini alıp ana EXE ile çalışma dosyalarını `dist\` altında üretebilir. `dist\` kökünde birden fazla EXE varsa `windows-build.json` ile ana EXE'yi belirtin. İsteğe bağlı sabit `app_id` aynı uygulamaya ait yükseltmeleri bağlar. `uninstall_data_files` yalnız doğrudan kurulum klasöründeki açıkça belirtilen veri dosyalarını kapsar.

Projenin kendi Inno tarifi varsa PackPilot onaylı tercihleri bir kopyasına uygular ve projeye özgü kurulum adımlarını korur. Özgün betik `-Version` kabul etmiyorsa bilinen kaynak sürümü kullanılır. Uygun Windows çıktısı olan Python, .NET, C/C++, Java ve Electron projeleri de ortak kurucuyu kullanabilir. Java için jpackage tarifi, Electron için kurucudan ayrı uygulama dosyaları gerekir. Web ve eklenti ZIP'lerinde Windows kurucu seçenekleri kapalıdır.

GitHub kaynağıyla ilerlerken kaynak kontrolü, test, derleme ve paket onayı aynı commit'e bağlanır.

## Test ve kaynak arşivi

```powershell
python packpilot_package.py . 1.3.24 --test
python packpilot_package.py . 1.3.24 --output C:\PaketCiktilari
```

İlk komut güncel paket ayarı, GitHub geçişi, kaynak teslimi ve Windows derleme sözleşmesi testlerini çalıştırır. İkinci komut SHA-256 dosya manifestli kaynak ZIP'i oluşturur. Daha geniş regresyon için `python tools/run_audit_tests.py -q` kullanılabilir. Kaynak ZIP'i geçmiş raporları, doğrulama ekran görüntülerini, hazır EXE'leri ve yerel çalışma dosyalarını içermez.

Temiz kurulum ve mevcut sürümden yükseltme, gerçek Windows kurucusuyla ayrı olarak doğrulanır.
