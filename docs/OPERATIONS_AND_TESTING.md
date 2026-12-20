## 1.3.29 · r441-audit-06

Kök dizindeki REGRESYON.md komutlarını kullanın. Çalışan işin kilidini silmeyin. Süreçlerin durduğunu doğrulayın, iş incelemesinden sonra açık onaylı kurtarmayı seçin. İmzayı ve uzak durumu yeniden doğrulayın. Taslak ve nihai yayın ayrı onay aşamalarıdır.

# PackPilot Derleme, Yayın, Kurtarma ve Test Kılavuzu


---

# PackPilot Derleme Kılavuzu (`BUILD.md`)
Bkz. `TESTING.md`, `ARCHITECTURE.md` ve `TECHNOLOGY_SUPPORT.md`.
- Yerel Portable EXE: `python generic_exe.py --source <klasör> --output <çıktı> --name <Ad> --version <Sürüm> --publisher <Yayıncı> --delivery-mode portable_exe --authorized`
- Tam Setup EXE: `--delivery-mode full --package-format setup`

---

# PackPilot Yayın Kılavuzu (`RELEASE.md`)
- Dinamik depo kimliği, Ed25519 şema 1 manifesti, ASCII hex imza, SHA-256 ve açık kullanıcı onayı zorunludur.
- Çoklu mimari (`x86`/`x64`/`arm64`) ve kanal (`stable`/`beta`/`preview`) meta verileri `packpilot_core/services/release_manager.py` üzerinden şema 1 uyumlu olarak üretilir.
- Kesilen uzak taslak/yayın işlemleri yeniden oluşturulmadan önce `reconcile_interrupted_remote_release` ile doğrulanır.

---

# PackPilot Kurtarma Kılavuzu (`RECOVERY.md`)
- Yerel kilit ve aşama kurtarma: `packpilot_core/managed_lease.py` (`test`, `build`, `generic-build:source|test|build|package`) ve `recovery_cli.py recover-local-lock`.
- Aşama bazlı devam ve geçersiz kılma: `packpilot_core/services/execution_engine.py`.
- Uzak taslak/yayın mutabakatı: `reconcile_interrupted_remote_release`.

---

# PackPilot Test, Derleme, Yayın, Kurtarma ve Geçiş Kılavuzu

## Test (`TESTING.md`)
Tek komutla Windows regresyon doğrulaması:
```powershell
powershell -ExecutionPolicy Bypass -File .\Run-PackPilot-Full-Regression.ps1
powershell -ExecutionPolicy Bypass -File .\Run-PackPilot-Full-Regression.ps1 -IncludeFullBaseline
```
10 test kategorisi (`smoke`, `unit`, `integration`, `security`, `adapter`, `qt-ui`, `performance`, `recovery`, `e2e-packaging`, `clean-windows-acceptance`) `packpilot_core/services/test_center_service.py` üzerinden yönetilir.

## Derleme (`BUILD.md`)
- Üretim yöntemleri: `Akıllı Otomatik`, `Yalnızca Çalıştırılabilir EXE (Portable)`, `Yalnızca Delta Yama (ZIP)`, `Yalnızca Yama EXE`, `Yalnızca Tam Setup EXE`, `Tam Setup EXE + Yama`.
- Portable EXE modunda kurulum paketi ve yama atlanır, tüm DLL/kaynak/eklenti dosyaları korunur, PE mimarisi ve SHA-256 doğrulanır.

## Yayın (`RELEASE.md`)
- Dinamik GitHub depo kimliği (`resolve_repository_by_id`) ve şema 1 Ed25519 manifesti korunur.
- `evaluate_prerelease_checklist` açık kullanıcı onayı olmadan `ready_for_publish=True` döndürmez.

## Kurtarma (`RECOVERY.md`)
- `packpilot_core/managed_lease.py` ve `packpilot_core/services/execution_engine.py` ile süreçler arası kilitleme, aşama bağımlılıkları, girdi değişikliğinde otomatik geçersiz kılma, aşamaya özgü `generic-build:*` yerel kurtarma ve uzak GitHub taslak/yayın mutabakatı (`reconcile_interrupted_remote_release`) sağlanır.

## Geçiş (`MIGRATION.md`)
- Kurulu `1.3.24` sürümleri düz kök modül yapısını kullanır ve Şema 2 (`packpilot_core`) imzalı kod katmanını reddeder (`PACKAGE_MIN_RUNTIME = '1.3.25'`).
- Yeni mimariye geçiş için `1.3.25` (veya üzeri) tam Setup kurulumu yapılmalı, ardından imzalı kod güncellemeleri bu taban üzerinde etkinleştirilmelidir.

---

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
