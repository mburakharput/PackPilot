# r438 — Kaynak Gönderimi işlem günlüğü sürekliliği

## Sorun
Kaynak seçimi işlem günlüğüne olay göndermiyor, özel depo doğrulaması sonunda
eski Otomatik/Uzman Modu aşaması günlük önceliğini alabiliyordu. Sonuç olarak
GitHub fark incelemesi sırasında yanlışlıkla `ANA AŞAMA · 1/8 · Kaynak` görünüyordu.

## Düzenleme
- Kaynak dosyası/klasörü yolu doğrulandığı anda Kaynak Gönderimi için tek adımlı,
  tamamlanmış işlem günlüğü oluşturulur. Bu, GitHub deposunun doğrulandığı veya
  bir PR'ın açıldığı anlamına gelmez.
- Özel depo doğrulama işçisi, işlem kimliğini, kendi başlığını ve tek adımlı
  günlüğünü açıkça sahiplenir. Sonuç bildirimiyle başarı veya hata gösterilir.
- Fark inceleme ve taslak PR işlemleri `[1/4]` veya `[1/6]` gerçek işçi
  olaylarıyla kendi günlüğüne geçer. Eski otomatik aşama kayıtları bu listeyi
  veya alt açıklamayı değiştiremez.
- Geçmiş günlük kanıtı silinmez; PR onayları, özel depo ve gizli anahtar
  kontrolleri korunur.

## Doğrulama
Hedefli kaynak gönderimi, aşama görünümü ve durum açıklaması testleri çalıştırıldı.
PySide6 olmayan bu ortamda gerçek Windows Qt arayüzü doğrulanmadı.
