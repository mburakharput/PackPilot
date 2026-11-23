# PackPilot r438 — kaynak temizliği ve test tarifi onarımı

## Çözülen hata

`PAKET_HATASI=Birden fazla Windows test başlatıcısı var; açık sözleşme gerekli` hatası,
PackPilot kaynak ağacındaki sürüm bazlı Windows test yardımcısı dosyalarının genel
başlatıcı keşfine aday olmasıyla tetikleniyordu. `test_recipes.describe` artık hiçbir uygulamayı isim veya dosya düzenine göre ayrıcalıklı
saymaz. PackPilot dahil bütün projeler için ilk tercih, uygulama kimliğine bağlanmış
`packpilot-tests.json` açık test sözleşmesidir. PackPilot kendi sözleşmesinde
`tools/run_audit_tests.py` üzerinden bütün `tests` klasörünü doğrulatır.
Sözleşmesiz belirsiz Windows başlatıcıları güvenlik gereği reddedilir.

## Temizlik

- Tarihsel `R*.md` raporları içerikleri korunarak `docs/GELISTIRME_GECMISI.md`
  içinde birleştirildi; 127 ayrı rapor kaldırıldı.
- Kullanılmayan 34 sürüm bazlı Windows test betiği veya başlatıcısı kaldırıldı.
- Ana test menüsü `Testi-Baslat.bat`, tam regresyon yürütücüsü
  `Test-Tam-Regresyon.ps1`, mevcut diğer desteklenen başlatıcılar ve tüm Python
  pytest test modülleri korundu.
- `PACKAGE_FILES_SHA256.json` kaynak bütünlüğü kayıtları yeni dosya kümesine
  göre yenilendi. README tarihsel belgelere artık birleşik dosya üzerinden işaret eder.

## Güvenlik ve sınırlama

- Herhangi bir uygulamada belirsiz birden fazla Windows test başlatıcısı varsa sistem
  halen açık sözleşme gerektirir ve **başarılı saymaz**.
- Mevcut r439 test kanıtı kaynak-kimliği düzeltmesi ve ilerleme günlük iyileştirmesi
  korunmuştur; Windows'ta gerçek MediaSist ve PackPilot uçtan uca kabulü
  ayrıca gereklidir.
- Bu kaynak arşivi bir yayımlanmış sürüm veya imzalı Setup EXE değildir.
