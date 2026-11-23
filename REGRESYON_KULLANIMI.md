# PackPilot r438 — Windows regresyon komutu ve ortami

ZIP'i yeni bir klasore acin. Windows 11 PowerShell'de kaynak kokunde su komutu calistirin:

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Regresyonu-Calistir.ps1 -Suite Full
```

- `-Suite Quick`, `-Suite Standard`, `-Suite Full` profilleri desteklenir. Full butun test kesfini kullanir.
- Mevcut `Test-Tam-Regresyon.ps1`, `.venv` sanal ortamini yoksa olusturur ve `requirements-test.txt` bagimliliklarini yukler. Gerekli Python 3 ve internet veya yerel pip onbellegi bulunmalidir.
- `-x` ilk basarisiz pytest testinde durur; toplanma/import hatalari da basarisiz sonuc verir.
- Testlerde Qt `offscreen` ayari kullanilir. Bu, gercek Windows gorunum kabul testinin yerine gecmez.
- Sonuclar `test-sonuclari/regresyon-*.log`, `.stderr.log`, `.xml` olarak kaydedilir.
- Betigin 300 saniyelik yeni cikti yok denetimi mevcuttur; uzun ve sessiz testlerde yanlis zaman asimi olasiligi vardir.
- Basari icin surecin cikis kodu 0 olmalidir. Atlanan testler ayrica incelenmelidir.
- Bu kaynakta testler calistirilmadi: Windows/PySide6 gereken kabul denetimi Windows'ta yapilmalidir.
