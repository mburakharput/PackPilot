# r438 — İmza → Yayın son aşama ve durum metni düzeltmesi

## Sorun

İmza ve GitHub yayın zinciri tamamlandığında, son alt aşama bazen yeşile dönmüyor; alt durum açıklaması ilk "Yayın dosyaları hazırlanıyor" metninde kalabiliyordu. Bu, arayüz ile yayın kanıtının birbirinden kopmasına neden oluyordu.

## Çözüm

- Yayın çalışanının doğrulanmış `UNIVERSAL_RELEASE_VERIFIED=` makbuzu; uygulama kimliği, sürüm, depo, etiket ve taslak/yayın türüyle birebir eşleştirilir.
- Makbuz doğrulandıysa tamamlanan yayın akışındaki **son dahil tüm alt aşamalar** `Tamamlandı` olarak gösterilir ve ilerleme %100 olur.
- Tamamlanmış bir **yayın** için alt açıklama `Sürüm yayımlandı ve doğrulandı`; **taslak** için `GitHub taslağı doğrulandı` olur.
- Makbuz eksik, yanlış veya sahteyse; süreç başarısız, iptal edilmiş veya kısmen bitmişse başarı mesajı ya da yeşil son adım üretilmez.
- Yeni işlem başlatılırken geçici son-yayın gösterim verisi temizlenir; sonraki işe taşınmaz.
- Yayın onayı, kurulum/test kanıtı, imza, dosya özeti ve GitHub doğrulaması **aynen korunur**. Bu düzeltme yayın yapmaz veya onay vermez.

## Doğrulama

Linux ortamında PySide6 gerektirmeyen ilgili modül testleri `86 passed`. Gerçek Windows masaüstü uçtan uca testleri bu ortamda çalıştırılmadı.
