# r438 Dokuzuncu regresyon hata düzeltmesi

- Hata: `tests/test_main_navigation_phase15.py::test_navigation_workspace_preserves_original_order_and_connections`.
- Neden: Gezinti bileşeni geliştirilmişken test, önceki bir AST gövdesinin sabit SHA-256 değerini şart koşuyordu.
- Çözüm: Sabit gövde özeti yerine önemli yapı sırası, bileşenlerin varlığı ve gerçek sinyal bağlantıları denetleniyor.
- Üretim kodu değiştirilmedi.
- Yerel doğrulama: ilgili 4 test; yakın regresyon testleriyle birlikte 27/27 başarılı.
- Windows tam regresyonunun kalan bölümü ayrıca çalıştırılmalıdır.
