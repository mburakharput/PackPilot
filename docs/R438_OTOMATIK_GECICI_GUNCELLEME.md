# r438 — Geçici dizine güvenli güncelleme ve kurulum

- `Güncellemeyi indir` artık kullanıcıdan kalıcı klasör istemez; sistemin geçici dizinindeki `PackPilot-Updates/pilotage-update-*` alanına indirir.
- Güvenilir Ed25519 manifesti, sürüm, SHA-256 ve dosya boyutu kontrolleri korunur. İndirme bittikten sonra kuruluma **ayrı, açık onay** alınır.
- Windows kurulu EXE modunda, bağımsız PowerShell bekleyici güvenilir Windows PowerShell üzerinden başlatılır. Kurulum dosyasını çalıştırmadan hemen önce SHA-256 değerini yeniden doğrular; Setup'ın bitmesini bekler ve **yalnızca çıkış kodu 0 ise** geçici indirme klasörünü siler.
- Setup başarısız/kapatılmışsa geçici dosyalar otomatik silinmez; hata araştırması veya tekrar deneme için kalır. Uygulama henüz Setup sonrasındaki bağımsız sağlık kontrolünü yapmaz: çıkış kodu 0, uygulamanın yeni sürümle başarıyla açıldığına dair kanıt değildir.
- Kaynak kod modunda kurulumu başlatma özelliği kapalı kalır; yalnızca indirme ve doğrulama mümkündür.
- Doğrulanmamış/hızlı delta güncellemesi kurulmaz; mevcut geri alma kanıtları ve imza politikası değiştirilmedi.
- Hedefli regresyon: `tests/test_r438_update_temporary_install.py` ve güncelleyici kablolama / güvenli aşamalandırma testleri.
