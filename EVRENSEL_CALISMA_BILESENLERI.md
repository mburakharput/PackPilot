# Evrensel çalışma bileşenleri — 1.2.6

Bu aşama, 1.2.5 salt-okunur kaynak incelemesinin üzerine dört öncelikli teknoloji için çıktı doğrulama katmanı ekler.

| Teknoloji | Yapılan | Kanıt sınırı |
|---|---|---|
| Python/PySide6 | `assets`, `resources`, `templates`, `static`, `public`, `translations`, `locales` klasörlerini güvenli kaynak ağacından PyInstaller'a ekler; PyInstaller'ın Qt hook'larını kullanır. | İlgili uygulamanın açıldığını kanıtlamaz. Paketleme Merkezi'nin kendisi için mevcut smoke testi korunur. |
| Electron | Derleme çıktısında tek kurulum EXE'sini ve PE biçimini doğrular; Electron builder/forge'ın kurulum içeriği garanti edilmiyor. | Installer içindeki `app.asar`, `resources`, native `.node` modülleri bu aşamada bağımsız biçimde açılıp test edilmez. Kurulum testi gerekir. |
| Next.js | Standalone çıktı varsa `server.js`, `.next/static` ve mevcut `public` dizinini tek aday klasöre taşır. | Windows kurulum dosyası veya başlatılmış sunucu değildir; web dağıtım adayıdır. Standalone yoksa mevcut `.next` akışı için statik/sunucu denetimi uygulanır. |
| .NET | Tek ana EXE, ana DLL, `runtimeconfig.json` ve `deps.json` veya `hostfxr.dll` varlığı kontrol edilir. | .NET runtime'ın hedef bilgisayarda kurulu olduğu ya da uygulamanın açıldığı ispatlanmaz. |

Kaynak bağlantıları/junction reddedilir, otomatik web indirmesi yapılmaz, yayın uygunluğu **false** kalır. `RUNTIME_PAYLOAD_VERIFIED` günlük olayı ve `paket-kaydi.json` kanıt alanı yalnızca denetlenen dosyaları temsil eder. Başarılı kurulum, ilk açılış, gerçek kullanıcı etkileşimi ve bağımsız bilgisayar testleri hâlâ gereklidir.

## Doğrulama

`py -3 -m pytest -q --tb=short` komutu ile Windows üzerinde tam regresyon testini çalıştırın. Teknik adaptör testleri: `py -3 -m pytest -q tests/test_runtime_payload_adapters.py`.
