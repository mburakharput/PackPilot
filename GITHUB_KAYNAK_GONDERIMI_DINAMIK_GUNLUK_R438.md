# PackPilot r438 — Kaynak Gönderimi / PR günlük ve kompakt görünüm

## Kapsam
- Windows `[WinError 206]`: `git add` dosya listesi tek bir komut yerine en fazla 64 öğe / 6000 UTF-16 karakter içeren güvenli gruplarda işlenir. Silme ve `--force` seçenekleri aynı kalır.
- Yayın Merkezi → Kaynak Gönderimi: depo doğrulama, fark inceleme, taslak PR oluşturma, incelemeye hazır yapma ve birleştirme her işlemde kendi gerçek işçi alt aşamalarını gösterir. İşlem günlüğü yanlışlıkla Uzman Modu'nun 8. Yayın aşamasındaki onay adımlarını göstermemelidir.
- İşlem günlüğü alt açıklaması çalışan alt iş başlığını takip eder; hata/iptal/tamamlanma için gerçek sonucu gösterir. Ekrandaki aşama sayıları ve çalışma olayı backend `[n/total]` işaretlerine bağlıdır. Başarı sadece gerçek işçi kanıtlarından türetilir.
- Kaynak Gönderimi'nin altı adımlı üst akışında, yalnızca depo doğrulama / güvenli önizleme / gerçek taslak PR sonucu doğrulandıktan sonra ilgili adım tamamlanmış görünür. UI tıklaması tek başına başarı değildir.
- Kompakt pencerede kaynak ve depo kartları dikey yerleşir; `Doğrula` düğmesi aşırı genişlemez ve uzun depo durum metni paneli taşırmaz. Numaralı adımların açıklamaları dar ekranda araç ipucu ve erişilebilir isimlerde korunur.
- Gerçek GitHub onayları, gizli anahtar taraması, workflow değişikliği kontrolü, otomatik merge/yayın yasağı korunur.

## Kontrol ve sınırlama
- İlgili modül ve regresyon testleri Python test ortamında çalıştırıldı.
- PySide6 ile Windows 800x600 gerçek görsel kabulü ve uzak GitHub PR uçtan uca testi bu ortamda çalıştırılmadı.
