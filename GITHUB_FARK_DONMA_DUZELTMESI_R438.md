# PackPilot r438 – GitHub fark ön incelemesi, Qt yanıt verme düzeltmesi

## Kod inceleme ve ölçüm
- `local_github_pr.py` karşılaştırmayı zaten subprocess içinde çalıştırıyor; tek başına 3 MB kaynak boyutu donmayı açıklamıyor.
- `main.py::_receive_worker_lines()` kaynakta 64 satırlık işçi gruplarını bir Qt olayında sonuna kadar işliyordu; `_worker_line()` her satırda günlük ve aşama görünümünü etkileyen işlemler yapabiliyor. Bu ana pencerenin gecikmesi için gerçek bir risk noktasıdır.
- Yerel Linux testinde 1300 dosya, yaklaşık 3 MB ile `github_source_sync.plan`: ~0.16 sn; `local_github_pr.changes`: ~0.12 sn. Windows/GitHub ağ koşulları için sonuç değildir.

## Yapılan değişiklikler
1. GitHub kaynak PR işi gelen mesajları Qt ana iş parçacığında en fazla 12 satır veya 12 ms bütçeyle işler. Arada Qt olay döngüsüne döner.
2. Bütün satırların işlenmesi tamamlanmadan `result` işlenmez. Ham günlük sırası korunur, mesaj atlanmaz.
3. GitHub eşitleme ve normal değişiklik karşılaştırmasına 0.5 sn aralıklı kaynak dosya ilerleme bildirimi eklendi. İlerleme yüzdesi uydurulmaz.
4. `gh repo clone` ve dosya karşılaştırması ayrı ayrı süre ölçümüyle kayda alınır.
5. Test/derleme/imzalama gibi diğer işlerin çıktı yönetimi değiştirilmedi.

## Kapsam ve sınırlama
- Bu düzenleme, kanıtlanmış bir Qt olay döngüsü riskini azaltır; kullanıcının Windows sistemindeki tüm donmaların ortadan kalktığı henüz doğrulanmadı.
- GitHub depo büyüklüğü, ağ, antivirüs ve Windows Qt profilinin etkisi ayrıca Windows'da gözlenmelidir.
- Yalnızca ön inceleme; otomatik PR oluşturma veya yayın onayı eklenmedi.

## Kontroller
- 52 ilgili test başarılı.
- Yeni `tests/test_r438_github_preview_responsiveness.py`, farklı mesaj grupları, FIFO, tamamlanma geciktirme, diğer işlerin semantiği, karşılaştırma son ilerleme durumunu kontrol eder.
- Python kaynakları compileall ile doğrulandı. PySide6/Windows gerçek arayüz testi bu Linux ortamında mevcut değil.
