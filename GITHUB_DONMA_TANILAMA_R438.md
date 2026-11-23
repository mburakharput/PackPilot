# r438 — GitHub fark incelemesi gerçek donma tanılaması

## Sorun
Windows'ta `Yayın Merkezi → Kaynak Gönderimi → Değişiklikleri İncele` sırasında
GitHub indirmesi bitiyor, `GitHub fark karşılaştırması: 1/1326` görüldükten sonra
PackPilot Python penceresi `Yanıt Vermiyor` durumuna geçiyor. Henüz gerçek kök neden
kanıtlanmamıştır.

## Eklendi
- `pr_freeze_diagnostics.StallMonitor`: normal çalışma sırasında kayıt yapmaz.
- PR incelemesi çalışırken GUI ana iş parçacığı QTimer 150 ms kalp atışı gönderir.
  2,5 saniye gecikirse ayrı Python thread'i tüm Python thread'lerinin stack bilgisini
  diske yazar. İzler 20 saniyede bir tekrarlanabilir.
- GitHub fark ön inceleme alt sürecinde son karşılaştırılan dosya, sırası ve çağrı
  yığını 6 saniye ilerleme olmayınca kaydedilir.
- Normal karşılaştırma, dosya bütünlüğü, güvenlik, taslak PR, silme ve imza
  kararları aynen korunur. Tanılama nedeniyle hiçbir dosya GitHub'a yüklenmez.

## Tanılama günlükleri
Windows'ta `%LOCALAPPDATA%\PackPilot\diagnostics` klasöründedir:
- `qt-gui-YYYYMMDD-HHMMSS-PID.log`: GUI'deki engellenen stack
- `github-compare-YYYYMMDD-HHMMSS-PID.log`: alt süreçteki son dosya ve stack

Donma sırasında bir dosya oluşturulmazsa bu da bulgudur. Python GIL'i de uzun süre
kilitliyse watchdog thread'i çalışamayabilir. Bu halde Windows dump/Process Explorer
incelemesi gerekebilir.

## Kullanıcı testi
1. Bu kaynağı çalıştır; yalnızca ZIP indirmek kurulu EXE'yi değiştirmez.
2. `Değişiklikleri İncele` işlemini tekrar dene.
3. Pencere birkaç saniye yanıt vermezse `%LOCALAPPDATA%\PackPilot\diagnostics`
   klasörünü aç ve oluşan logları incele.
4. Günlükler yerel Windows klasör yolları ve Python çağrı yığınları içerebilir.
   Paylaşmadan önce özel dizinleri veya diğer hassas bilgileri kontrol et.

## Sınırlar
- Gerçek Windows Qt donması burada yeniden üretilemedi.
- Yeni ilerleme animasyonları veya gerçek PR gönderimi bu değişiklikte yok.
- Donma kanıtı alındıktan sonra ilgili fonksiyona hedefli düzeltme yapılmalıdır.
