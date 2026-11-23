# Uzman Modu — dış paket yerel imzalama (r438)

**Kullanım:** Uzman Modu → İmza ve Güvenlik → Paketi İmzala → **Bilgisayarımdaki dış paketi imzala (yerel imza)**. Önceden derlenmiş EXE veya ZIP dosyasını seçin; uygulama için küçük harfli kimlik girin. PackPilot, `external-<kimlik>` anahtar ad alanını kullanır. Anahtar yoksa yeni Ed25519 anahtarı oluşturma veya kullanıcıca doğrulanmış var olan anahtarı içe aktarma seçeneği sunar. Dosya özeti ve imza parmak izi denetlenerek son onay alınır.

**Etkisi:** Yalnızca orijinal EXE/ZIP yanında `.sig` ve `.sha256` üretir. Dosyayı yeniden DERLEMEZ. Windows Authenticode imzası oluşturmaz, mevcut test/derleme/kaynak makbuzu üretmez, otomatik GitHub yayın izni vermez ve Uzman Modu'nun imza aşamasını yayın yetkisi için yeşile zorlamaz. Kaynak kayıtları olmayan dosya, PackPilot'un doğrulanmış derlemesi sayılmaz.

**Kayıtlı veya eski PackPilot derlemesi:** Aynı menüde `Son doğrulanmış derlemeyi imzala` ve `Önceki PackPilot derlemesini seç` seçenekleri bulunur; önceki makbuz denetimleri korunur. Kurtarma yolu eski paket kayıtlarının varlığını ve uygulama eşleşmesini arar. Dış paket yolu için bu gerekmez, ama bu yol yayın kanıtı yerine geçmez.

**Güvenlik:** Kimlik sınırlandırması, güvenli dosya türü, symlink/junction engeli, imza öncesi/sonrası SHA-256, kayıtlı anahtar parmak izi ve son imzanın açık anahtarla doğrulanması korunur. Resmî güncellemelerde güvenli açık anahtar geçişi gerekir.

**Windows doğrulaması:** Bu Linux ortamında Qt masaüstü diyaloğu ve Windows kurulum imzası uçtan uca çalıştırılamadı. Kullanıcı Windows'ta yeni kaynaktan başlattığı PackPilot ile üç menü seçeneğini ve UI bildirimini ayrıca denetlemelidir.
