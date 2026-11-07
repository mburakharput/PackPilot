# 1.2.3 — Ayarlar test kapsamı düzeltmesi

- `tests/test_embedded_settings_645.py` içindeki dosyanın tamamında `dialog.exec()` yasaklayan eski beklenti kaldırıldı.
- `_build_settings_page` ve `_open_settings` fonksiyonları AST üzerinden denetleniyor; Ayarlar'ın ana `stage_stack` içinde açılması ve modal `QDialog` kullanılmaması korunuyor.
- `closeEvent` içindeki güvenli işlem durdurma/kapatma onayı için `dialog.exec()` kullanılmasına izin veriliyor ve ayrı regresyon testiyle korunuyor.
- Uygulama motoru veya UI davranışı değiştirilmedi; yalnızca test kapsamı ve paket belgeleri güncellendi.

## Test kanıtı

- Bu ortam: `PYTHONPATH=. python -m pytest -q tests/test_embedded_settings_645.py` → **5 passed**.
- Tüm test paketi bu ortamda PySide6 eksikliğinden test toplama sırasında duruyor.
- Kullanıcının önceki Windows sonucunda 1216 başarılı / 1 başarısız raporlandı; bu sürümde Windows'ta yeni tam test koşusu henüz yapılmadı.
- Windows kurulum EXE'si bu revizyon için doğrulanmadı.
