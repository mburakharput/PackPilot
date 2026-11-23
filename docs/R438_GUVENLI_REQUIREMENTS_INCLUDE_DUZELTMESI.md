# Genel test bağımlılığı içe aktarma düzeltmesi

`project_test_environment.declared_requirements` artık yalnızca kaynak içinde kalan basit `-r dosya.txt` satırlarını güvenli olarak kabul eder. İç içe dosyalar okunur, bağımlılıklar birleştirilir, her dosya test ortamı kimliğine SHA-256 girdisi olur. Döngüler, klasör dışı yollar, simgesel bağlantılar, eksik dosyalar, pip seçenekleri, URL/VCS ve editable bağımlılıklar reddedilir. PackPilot'a özel istisna eklenmemiştir.

İlgili regresyon sonucu: 43 geçti. Windows üzerinde tam test/derleme akışı henüz çalıştırılmadı.
