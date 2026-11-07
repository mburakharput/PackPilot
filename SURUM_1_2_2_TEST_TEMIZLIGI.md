# 1.2.2 — Test uyumluluğu ve temiz kaynak

Bu paket, 1.2.1 kaynak kodunun **test uyumluluğu düzeltmesidir**. Uygulamanın dahili `VERSION.txt` değerine dokunulmadı; yayımlanmış bir sürüm veya doğrulanmış Windows kurulum dosyası değildir.

- `tests/test_automatic_mode_ui.py`: her zaman görünen **İŞLEM GÜNLÜĞÜ** başlığına ilişkin eski beklenti güncellendi.
- Aynı test dosyasındaki iki ayrı `automatic_progress_panel.isVisible()` beklentisi, kaldırılmış ikinci ilerleme panelinin gizli kalacağı şekilde güncellendi.
- Başarısız/atlanan aşama durumlarının korunduğu kontrol edildi.
- `tests/test_single_journal_contract_122.py`: güncel tek-günlük davranışı için platform bağımsız regresyon denetimi eklendi.
- Derleme motoruna, imza doğrulamasına ve iş durdurma mekanizmasına bu düzeltmede dokunulmadı.

## Test sınırı

Bu çalışma ortamında PySide6 kurulu olmadığından **Windows GUI testlerinin tamamı çalıştırılamadı**. Windows'ta aşağıdaki komutla önce doğrudan ilgili test, ardından bütün suite çalıştırılmalı:

```powershell
py -3 -m pytest -q tests/test_automatic_mode_ui.py
py -3 -m pytest -q --tb=short
```

Testler geçmeden otomatik paketleme başarılı ilan edilmemelidir. Testlerden sonra gerçek bir Windows `.exe`/Setup çıktısının doğrulanması gerekir.
