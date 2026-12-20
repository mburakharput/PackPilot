# Aşama 12 — Çoklu mimari ve yayın kanalları

## Kaynak doğrulama akışı

- Ayrı release-set belgesi schema 3 oldu; eski schema 1 updater manifesti değiştirilmedi ve yeni release seti legacy updater tarafından tüketilmiyor.
- İmzalı belge uygulama/depo kimliği, kanal, monoton sürüm, `minimum_runtime`, release tag ve mimari dosya kayıtlarını bağlar. Kurulu sürüm minimum runtime'ı karşılamıyorsa veya sürüm aynı/eski ise reddedilir. Stable/beta/preview seçimi güvenilir çağıran konfigürasyonuyla eşleştirilir; kurulu kanaldan farklı seçim açık `channel_switch_approved` olmadan reddedilir.
- x86, x64 ve ARM64 kayıtları ayrı PE mimarisi, target triple, derleyici/sürüm/SDK metaverisi, EXE boyutu/SHA-256 ve aynı mimariye/target'a bağlı bağımlılık envanteri yan dosyasını içerir. Her mimari ve envanter, seçilmemiş olsa bile doğrulanır. Dosya adı çakışmaları, mimari karışması, bozuk envanter ve içerik değişikliği reddedilir.
- `build_release_set_payload` yerel aday ölçümlerini oluşturur; imzalama/remote yayın/kurulum yetkisi vermez. Doğrulama sonucu `installed_architecture_verified=false`, `remote_verified=false`, `publication_authorized=false`, `installation_authorized=false` kalır. Setup EXE'nin bootstrap mimarisi kurulu payload mimarisi kanıtı sayılmaz.

## Test ve gerçek ortam sınırı

- Çoklu mimari/kanal ve bağlantılı kabul-regresyonu: **69 geçti, 1 atlandı**. Atlanan, Windows'a özgü gerçek derleyici kabulidir.
- Resmi hedefli regresyon: **612 geçti, 0 başarısız, 7 atlandı** (619 test, 43 dosya, 78,44 sn). Kanıt: `evidence/Stage12-targeted-regression-2026-12-16.xml`.
- Testler x86/x64/ARM64 sentetik PE'leri ve geçici imza anahtarlarını kullandı. Bu gerçek Windows linker/SDK derlemesi, Setup kurulumu, updater kurulumu veya uzaktan yayın değildir. Üç mimari için gerçek toolchain/target derleme, yayın, minimum-runtime geçişi ve kurulu payload mimarisi kabul edilmedi. İmzalı toolchain metadata gerçek derleyicinin çalıştırıldığını tek başına kanıtlamaz.

## Karar

Aşama 12'nin yerel imzalı aday formatı/doğrulama kaynak işi tamamlandı; gerçek mimari derlemeleri ve uçtan uca yayın/güncelleme kabulü ortam engeli olarak açık. Aşama 11'in Windows Sandbox engeli de açık kaldı. `full_windows_verified=false`, `release_ready=false`, `publication_authorized=false`; hiçbir yayın veya kurulum yapılmadı.
