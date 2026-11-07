# Paketleme Merkezi — 1.2.0 işlem yaşam döngüsü düzeltmesi

## Yapılanlar

- Üstteki `İşlemi durdur` kontrolü kaldırıldı; `Kopyala`, `Temizle` ve `Ayrıntılı günlük` ile **aynı İşlem Günlüğü araç satırına** taşındı.
- Desteklenen `workflow.py`, `generic_exe.py` ve `local_delivery.py` komutlarında iptal dosyası üzerinden güvenli aşama sınırı isteği devam ediyor. İlk durdurma isteği sonrasında `Zorla sonlandır…` görünür; kullanıcı ayrıca onay verirse yalnızca uygulamanın başlattığı yerel süreç ağacı sonlandırılır.
- Güvenli aşama iptali olmayan işlemlerde **ilk tıklama bile** olası yan etkiler konusunda uyarır ve açık onay ister. Özellikle uzak GitHub/yayın işlemlerinin geri alınmış olduğu **iddia edilmez**.
- Windows'ta yalnızca uygulamanın sahip olduğu PID ile `taskkill /PID <pid> /T /F`, Unix'te ayrı oturum süreç grubu kullanılır. Alt süreç ağacı sonlandırma Qt ana iş parçacığında çalışmaz.
- Son 120 saniyedir stdout/stderr gelmeyen işlemde uyarı gösterilir. Sessizlik, otomatik olarak kilitlenme veya başarısızlık sayılmaz; işlem otomatik öldürülmez.
- Uygulama kapanırken `Çalışmaya devam et` veya `Durdur ve kapat` seçimi sunulur. Durdurma reddedilirse uygulama kendiliğinden kapanmaz. Gerçek iş parçacığı sona ermeden kapanılmaz.
- İptal/force-stop `130` olarak raporlanır; eksik kurulum dosyası yayınlanmış veya doğrulanmış sayılmaz.

## Sınırlar ve kalan kontrol

- Windows + PySide6 üzerinde uçtan uca iptal/kapatma ve gerçek EXE kurulum doğrulaması **bu ortamda çalıştırılamadı**.
- Zorla sonlandırma, uygulamanın dış sistemlerde başlattığı işleri geri almaz. Süreç zorla öldürülürse çocuğun `finally` ile yaptığı geçici çalışma alanı temizliği çalışmayabilir; güvenli kurtarma/temizlik ek kontrol gerektirir. Başka uygulamalara ait dosyalar otomatik silinmez.
- 2 dakika sessizlik, derleme sırasında normal olabilir. Dolayısıyla süresiz işlem otomatik başarısız sayılmaz, kullanıcının kararına bırakılır.

## Kontrol

`py -3 -m pytest -q` ve `py -3 main.py` komutlarını Windows'ta çalıştırın. Bir paketleme işi başlatın; önce aşama sınırında durdurmayı, gerekirse onaylı zorla sonlandırmayı, ardından kapatma seçimini ayrı denemelerde test edin. **Gerçek yayın/test işlerinde zorla sonlandırma denemeyin.**
