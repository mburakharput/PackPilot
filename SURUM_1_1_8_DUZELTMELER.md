# 1.1.8 — Günlük ve Windows kurulum düzeltmesi

- Başlık: İŞLEM GÜNLÜĞÜ. Dar pencerede 2 aşama, sabit 39 px aşama alanı.
- Aşama rengi: ✓ tamamlandı yeşil, çalışıyor mavi, başarısız kırmızı.
- Yüzde/çubuk aşamaların altında ve sola hizalı; bu aşama tamamlanma oranıdır.
- Günlüğü büyüt, teknik çıktıyı aynı ana işlem alanında gösterir; ayrı pencere açmaz.
- Kopyala, gizli durumda da tam teknik günlüğü panoya kopyalar.
- Önceki Windows günlüğünde PyInstaller EXE başarıyla oluştu; Inno Setup `Unknown constant Package Pilotage` hatası oluştu.
- `common_setup_template` içinde AppId artık süslü parantezsiz sabit metindir; Inno constant olarak yorumlanmaz.
- Windows üzerinde kurulum EXE üretimi ve çalıştırma testi ayrıca gereklidir.
