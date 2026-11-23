# r438 — İmza ekranı boşken mevcut paketten devam

## Hata
Uzman Modu imza sayfasında uygulama/kaynak seçimi kaybolduğunda mavi `Paketi İmzala` eylemi disabled yapılıyordu; var olan paket seçilemediğinden önceki kurtarma seçeneği hiç açılamıyordu.

## Düzeltme
- Bir işlem yürütülmüyorken birincil imzalama düğmesi, uygulama seçilmemiş olsa bile tıklanabilir.
- Önceki derlemeden devam yolu, mevcut EXE/ZIP ve kalıcı `paket-kaydi` makbuzunu yeniden doğrular; ayrıca kayıtlı *yönetilen derleme işinin* gerçek `build` kanıtını zorunlu kılar.
- `app_id` sadece etkin proje kataloğundaki tekil ve kayıtlı kimlikle eşleşiyorsa uygulama ve sürüm, operatör onayından sonra arayüze alınır. Dosya adı kullanılarak kimlik tahmini yapılmaz.
- İmza öncesi ve sonrasında SHA-256 ve imza anahtarı yeniden kontrol edilir. Önceden seçilmiş farklı uygulama reddedilir.
- Yerel Ed25519 imzası test/kurulum/kamuya yayın onayı sayılmaz; eski paket silinmez veya tekrar derlenmez.

## Kullanım
Yeni kaynaktan uygulamayı açın. Uzman Modu > İmza ve Güvenlik > Paketi İmzala > Evet > eski EXE/ZIP dosyasını seç > kaydı doğrula ve onayla. Paketle birlikte `.pilotage-receipts` ve yönetilen iş klasörü korunmalıdır. Derleme kaydı eksik veya doğrulanamıyorsa güvenli biçimde işlem durdurulur.

## Testler
`tests/test_r438_resume_existing_verified_build.py` içinde boş sayfa, yanlış/çift AppId, yanlış seçili uygulama ve mevcut kurtarma senaryoları doğrulanır. Sonraki Windows/Qt kabul testi gereklidir.
