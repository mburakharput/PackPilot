# r438 – Sekizinci regresyon düzeltmesi

Windows tam regresyonunda 3293 önceki test atlandı, 17 test geçti ve `tests/test_r438_stability_metadata_gate.py::test_current_revision_and_report_are_real` başarısız oldu. `PACKAGE_INFO.json` içindeki `current_report` değeri kaynak temizliğine uygun olarak `docs/R438_TEST_AKISI_DURAKLATMA_KARARLILIK.md`; test ise yalnızca kök düzeyde dosya adı kabul ediyordu.

Test, kök markdown dosyası veya `docs/` altındaki tek düzey markdown dosyasını kabul edecek şekilde güncellendi. Dosyanın gerçekten mevcut olması, symlink olmaması ve gerçek yolunun proje kökünde kalması denetleniyor. Geçersiz ve kaçış içeren yol örnekleri aynı test içinde reddediliyor. Üretim kodu ve yayın izinleri değiştirilmedi. Windows tam regresyonu henüz tamamlanmış değildir.
