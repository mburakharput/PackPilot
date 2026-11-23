# r438 — İlk tam regresyon hatası düzeltmesi

## Windows bulgusu

23.11.2026 Windows tam regresyonda pytest 4.348 test topladı; 216 test başarılı olduktan sonra `tests/test_automatic_mode.py::test_cancel_result_and_stage_plan_reach_persistent_and_visible_summaries` ilk başarısızlıkla durdu (1 dk 36 sn). Fail-fast doğru çalıştı.

## Değişiklik

`tests/test_automatic_mode.py` içindeki eski `error=message, cancelled=result == 130` kaynak dizgesine bağımlı kontrol kaldırıldı. Bunun yerine tamamlanma işleyicisindeki geçmiş yazma bağlantısı AST ile denetleniyor; `OperationQueue.record_external_result` ile başarılı, başarısız ve iptal edilmiş iş kayıtları gerçek dosyaya yazılıp yeniden açıldığında statüleri, hata metinleri ve tamamlanma alanları doğrulanıyor. Mevcut kaynak kodu davranışı değiştirilmedi; güvenlik kapıları gevşetilmedi.

## Gerçekleştirilen kontroller

- Hedef test: 1 başarılı.
- İlişkili seçilmiş testler: 40 başarılı, PySide6 gerektiren 2 test bu Linux ortamında seçilmedi.
- Windows'taki 4.348 testlik tam regresyon **henüz bu yeni pakette tekrar çalıştırılmadı**. İlk sonraki hata çıkarsa aynı log ve JUnit XML ile değerlendirilmelidir.

## Windows tekrar komutu

`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Regresyonu-Calistir.ps1 -Suite Full`

Testleri ilk başarısızlıkta durdurma davranışı korunur.
