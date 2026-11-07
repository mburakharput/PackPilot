# Package Pilotage 1.3.2 — Uyarlanabilir Sol Menü

## Yapılanlar
- Geniş pencerede tam isimli sol menü (216 piksel) ve doğru sayfa geçişleri.
- 1080 pikselin altında, aynı hedeflere bağlı **☰ Menü** açılır menüsü. Metinler kısaltılmaz, punto küçültülmez.
- Otomatik/Manuel modlarda seçili sayfa iki menüde de senkronize.
- Manuel iş akışı paneli korunur; ana İşlem Günlüğü ve yüzde göstergesi yerinde kalır.
- Pencere yeniden büyütülünce kalıcı sol menü geri gelir.

## Kontroller
- Kaynak ve davranış sözleşmeleri: **31 geçti, 1 atlandı** (Qt gerektiriyor).
- Python sözdizimi: doğrulandı.
- Tam pytest: bu Linux ortamında PySide6 bulunmadığı için test toplamada hata verdi.
- Gerçek Qt pencere testleri: `tests/test_navigation_responsive_qt_132.py` (Windows üzerinde denenmedi).
- Windows kurulum/başlatma/çıktı: henüz denenmedi.

## Windows kabul komutları
```powershell
py -3 -m pytest -q --tb=short
py -3 main.py
```

Uygulama açıldığında pencereyi 1280x720, 1024x768 ve 800x600 boyutlarında deneyin. Menü adları kesilmeden açılmalı, otomatik ve manuel mod geçişleri çalışmalıdır.
