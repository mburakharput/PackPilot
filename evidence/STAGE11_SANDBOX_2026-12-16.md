# Aşama 11 — Windows Sandbox durum raporu

## Kaynak güvenlik davranışı

- Sandbox çalıştırma ayrı, deneysel CLI yolunda ve `--approve-isolated-build` açık onayı gerektiriyor. Kaynak/SDK özetleri derleme öncesi ve kopya sonrası doğrulanıyor; hassas profil, token, anahtar ve sertifika girdileri reddediliyor. Kaynak, SDK ve kontrol eşlemeleri salt okunur; yalnız aday çıktı eşlemesi yazılabilir; ağ varsayılan kapalı.
- Oturum kimliği açıkça bağlanıyor; iptal/süre aşımında yalnız sahip olunan oturum durduruluyor. Durdurma belirsizse eşlenen alan karantinada bırakılıyor. Günlük gerçek ilerleme olarak aktarılıyor fakat başarı kanıtı sayılmıyor.
- Çıktı ancak oturum durdurulduktan sonra boyut, envanter SHA-256, PE yapısı, hedef mimari ve sağlanmışsa ürün sürümü denetiminden geçiyor. Aday `untrusted_candidate`; yayın ve üretim kanıtı değil. Sandbox hatasında ana sistemde derleme fallback'i yok.
- `bind_sandbox_candidate` Expert/Oto modlara bağlamayı gerçek kabul olmadan reddediyor. İmzalama ve yayın Sandbox dışında kalıyor. CPU/disk sert kotası desteklenmiyor; bellek ve süre doğrulaması olsa da bunlar tüm kaynak sınırlarını karşılamıyor.

## Bu makinedeki salt okunur kabul kontrolü

`python tools/run_sandbox_build.py status` sonucu:

- Windows build: **26300** (minimum 26100).
- `wsb_cli`: **yok**.
- `sandbox_feature_present`: **false**; `suitable`: **false**.
- `cpu_quota_supported`: **false**; `disk_quota_supported`: **false**.
- `host_fallback`: **false**; `production_pipeline_bound`: **false**; `acceptance_verified`: **false**.
- Sandbox oturumu başlatılmadı; Windows özelliği etkinleştirilmedi; yeniden başlatma/admin değişikliği yapılmadı.

## Testler

- Sandbox güvenlik grubu: **54 geçti, 0 başarısız, 1 atlandı** (`tests/test_r447_sandbox_and_links.py`, `tests/test_stage11_sandbox_host.py`). Atlanan test Windows dışı korumadır. Sahte CLI testleri gerçek Sandbox kabulü değildir.
- Resmi hedefli regresyon: **606 geçti, 0 başarısız, 7 atlandı** (613 test, 43 dosya, 77,67 sn). Kanıt: `evidence/Stage11-targeted-regression-2026-12-16.xml`.

## Karar

Aşama 11 **engelli ve tamamlanmamış**. Bu Windows ana makinede Sandbox CLI/özelliği yok; sert CPU/disk kotası da sağlanmıyor. Bu nedenle gerçek Windows oturumu/derleme kabulü yapılamadı, Expert/Oto üretim akışına bağlanmadı ve üretim etkinleştirilmedi. `full_windows_verified=false`, `sandbox_production_enabled=false`, `release_ready=false`, `publication_authorized=false` korunur. Bu aşamanın tamamlanması, Windows Sandbox özelliği/CLI bulunan uygun bir makinede ve gerçek kaynak/SDK/plan ile açık kullanıcı onaylı kabul gerektirir.
