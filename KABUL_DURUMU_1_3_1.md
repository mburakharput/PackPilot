# Package Pilotage 1.3.1 — Sol ana menü

- Sabit 182 px ana navigasyon: Ana Sayfa, Projelerim, Otomatik Mod, Manuel Mod, İşlem Geçmişi, İşlem Kuyruğu, Windows Test Merkezi, Ayarlar.
- Otomatik modda teknik iş akışı sidebar gizlenir; kalıcı ana menü görünür kalır.
- Manuel modda teknik iş akışı sidebar gösterilir; ana menü yerinde kalır.
- Tekrarlanan üst gezinme düğmeleri gizlendi, sinyal bağlantıları korundu.
- PySide6 `QBoxLayout.addLayout()` geçersiz üçüncü parametre kaldırıldı.
- İşlem Günlüğü ve sağ alt ilerleme korunuyor.

## Doğrulama

Kaynak statik/sözdizimi testleri bu ortamda yapılır. PySide6 mevcut olmadığından Windows Qt görsel kabul testi **henüz denenmedi**. Windows'ta `py -3 -m pytest -q --tb=short` ve `py -3 main.py` ile doğrulayın.
