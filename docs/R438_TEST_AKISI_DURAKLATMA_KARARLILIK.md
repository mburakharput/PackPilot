# r438 — Proje test akışı: ilk hatada durma, ölçülen ilerleme ve güvenli duraklatma

## Uygulanan değişiklikler

- PackPilot'un kaynakta tanımlı `tools/run_audit_tests.py` pytest başlatıcısı varsayılan olarak `--maxfail=1` uygular. Doğrudan `python -m pytest` kullanan genel açık test sözleşmelerine de aynı seçenek çalıştırma sırasında eklenir; kaynak sözleşmesindeki komut değiştirilmez.
- Test Merkezi'nde "Başarısızlıktan sonra devam et" seçeneği varsayılan olarak kapalıdır. Kullanıcı açıkça etkinleştirdiğinde toplu hata raporu alınabilir.
- Verbose pytest çıktısındaki **gerçek** `collected N items` ve kesin sonuç satırlarından (`PASSED`, `FAILED`, `ERROR`, `SKIPPED`, `XFAIL`, `XPASS`) canlı test ilerleme olayı oluşturulur. Çıkış kodu nihai sonucu belirlemeye devam eder. Zaman veya ilerleme yüzdesinden başarı üretilmez.
- Pytest dosya bazlı izole çalıştırmalarda her alt sürecin yerel `1/1` sayacı, genel test koleksiyonu için tutulan `1/N` sayacını artık kirletmez.
- Kompakt test günlüğüne gerçek tamamlanan/toplam test ve varsa başarısız test sayısı aktarılır; başarısız test adı canlı işlem durumunda belirtilir.
- PackPilot'un kendi pytest başlatıcısı işlem kontrolünü test başlama sınırlarında gözlemler: `Duraklat` isteği sonraki teste geçişi engeller, kontrol kaydı gerçekten `paused` durumuna geçince arayüz bu durumu gösterir; `Devam Et` ile aynı süreç kaldığı yerden sürer. Devam öncesinde bağlı kaynak anlık görüntüsü tekrar doğrulanır. **Hâlen yürütülen tek bir testin ortasında anında durdurma garantisi verilmez.** Diğer test araçlarında aynı test-başı kontrol noktası sağlanmıyorsa işlem yalnızca sonraki güvenli aşama sınırında duraklatılır.
- İşlem sonucu başarısızsa mevcut test kanıtı ve derlemeye geçiş kontrolleri korunur; hiçbir hata başarı olarak işaretlenmez.

## Doğrulama

- Odaklı regresyon: **92 başarılı, 1 atlanan** (Linux/Python).
- Ek testler: izole pytest koleksiyonundaki global ölçüm testleri dahil **10 başarılı**.
- Gerçek pytest alt süreç deneyi: istekte durakladı, işlem `paused` durumuna geçti, açık devam komutundan sonra aynı süreçte **2 test başarılı** tamamlandı.
- Gerçek başarısız pytest süreci: ilk hatada durdu, sonraki test çalışmadı, başarısızlık bilgisi akışa iletildi.
- Daha büyük birleşik regresyon çalışması bu ortamın süre sınırına takıldı; tamamlandığı iddia edilmiyor.
- PySide6 kurulu olmadığından Qt UI temelli iki test ve Windows özgü işlem kontrolü henüz doğrulanmadı; Windows kabul testi gereklidir.

## Kalan kabul koşulları

1. Windows uygulamasında canlı `Test Merkezi → Proje Testi → Derleme` senaryosunu çalıştır.
2. Test sırasında Duraklat'a bas: bir sonraki pytest testi başlamadan gerçek duraklama onayı gelmeli; Devam Et aynı süreci sürdürmeli.
3. Bir testi bilerek başarısız yap: sonraki test çalışmamalı, başarısız test adı ve sayısı görünmeli, hiçbir başarı kanıtı veya derleme oluşturulmamalı.
4. Pytest dışındaki araçlarda anlık güvenli duraklatma desteği yoksa "duraklatma istendi" durumu korunmalı; yanlış şekilde "duraklatıldı" denmemeli.

**Durum:** Windows uçtan uca kabulü tamamlanmamış geliştirme adayı. Yayın onayı verilmedi.
