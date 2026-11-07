# Paketleme Merkezi — Birleştirilmiş düzeltme notları

Önceki sürüm notları arşiv amaçlı birleştirilmiştir.


---

## SURUM_1_1_4_DUZELTME.md

# 1.1.4 Test ve görünüm uyumu

- Günlük paneli kompakt; aşamalar yalnızca panel içindeki renkli satırlarda gösterilir. Tamamlanan satırda yeşil ✓ işareti vardır.
- % değeri **tamamlanan aşama sayısının oranıdır**, derleyiciye ait gerçek çalışma yüzdesi değildir; işlem çıktısındaki rastgele yüzdelere göre değişmez.
- Ayrıntılı teknik günlük varsayılan olarak gizli, düğmeyle erişilebilir. İş kayıtları silinmez.
- Eski tasarımı varsayan 6 regresyon testi güncel işleyişe uyumlu kontrollerle yenilendi. İlgili testler devre dışı bırakılmadı.
- Testler başarısızsa EXE derlemesi güvenli biçimde başlatılmaz. Gerçek Windows PyInstaller oluşturma ve çalıştırma testi ayrıca gereklidir.



---

## SURUM_1_1_5_KOMPAKT_GUNLUK.md

# 1.1.5 – Dar Pencere Günlük Düzeni

Otomatik modda beş satırlık günlük ile renkli aşama panelinin aynı anda gösterilmesi kaldırıldı.
Aşama paneli sabit 78 px; son/aktif aşamalar arasında en fazla üç satır gösterilir.
Üst durum alanı 62 px ile sınırlıdır. Tam günlük isteğe bağlı açılır.
Başarılı aşama için yeşil onay, çalışma için mavi, hata için kırmızı durum stili korunur.
Bu güncelleme paketleme motorunu değiştirmez.



---

## SURUM_1_1_6_GUNLUK.md

# Paketleme Merkezi — İşlem Günlüğü 1.1.6 arayüz revizyonu

- Yineleyen “Proje türünü tanı ve paket hazırla” başlığı gizlendi.
- İşlem bilgisi ve en fazla üç renkli aşama satırı üstte; sabit aşama tamamlanma yüzdesi altta.
- Başarılı aşamalar yeşil onay işaretli; çalışan mavi, hata kırmızı.
- İşlem Günlüğü kompakt: kısa durum paneli; ayrıntıları açmak için aynı panelde “Günlüğü büyüt” kullanılır.
- Ayrı diyalog kaldırıldı. Kopyala her zaman görünür ve tüm kayıtları kopyalar.
- Küçük pencerede aşama paneli sabit 63 piksel; ayrıntı kapalıyken teknik günlük yer kaplamaz.
- Gerçek Windows Qt testi ve gerçek EXE derlemesi ayrıca doğrulanmalıdır.
- Önceki başarısızlık raporunda 6 test hatası vardı; bu arayüz paketi EXE üretimini doğrulamaz.



---

## SURUM_1_1_8_DUZELTMELER.md

# 1.1.8 — Günlük ve Windows kurulum düzeltmesi

- Başlık: İŞLEM GÜNLÜĞÜ. Dar pencerede 2 aşama, sabit 39 px aşama alanı.
- Aşama rengi: ✓ tamamlandı yeşil, çalışıyor mavi, başarısız kırmızı.
- Yüzde/çubuk aşamaların altında ve sola hizalı; bu aşama tamamlanma oranıdır.
- Günlüğü büyüt, teknik çıktıyı aynı ana işlem alanında gösterir; ayrı pencere açmaz.
- Kopyala, gizli durumda da tam teknik günlüğü panoya kopyalar.
- Önceki Windows günlüğünde PyInstaller EXE başarıyla oluştu; Inno Setup `Unknown constant Package Pilotage` hatası oluştu.
- `common_setup_template` içinde AppId artık süslü parantezsiz sabit metindir; Inno constant olarak yorumlanmaz.
- Windows üzerinde kurulum EXE üretimi ve çalıştırma testi ayrıca gereklidir.



---

## 1.1.9 — Tek kompakt günlük ve ortak aday doğrulama

- Tek günlük panelinin alt satırında tam genişlik ilerleme çubuğu ve sağında yüzde bulunur.
- `N/M aşama tamamlandı` durumu ana pencerenin en alt durum çubuğunda gösterilir; `İşlem çalışıyor...` tekrarı kaldırılmıştır.
- Ana işlem sayfasında `Ayrıntılı günlük` / `Ayrıntıları gizle` düğmesi çalışır; tam günlük kopyalanabilir.
- Python, Electron, Next.js, Node ve .NET adaylarının ortak, salt-okunur SHA-256 ve çıktı-türü doğrulaması `candidate_validation.py` ile yapılır.
- Ortak denetimler `generic_exe.py` akışının Python, Electron, Node/Next.js ve .NET aday denetimine bağlanmıştır.
- Doğrulama, imza / yayın uygunluğunu veya gerçek kurulum/yükseltme başarısını kanıtlamaz.
