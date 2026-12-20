> **Güncel kaynak adayı: `r441-stage14-source-delivery-2026-12-17` (uygulama 1.3.29).** Geçerli durum ve kabul sınırları: [GELISTIRME_DURUMU.md](GELISTIRME_DURUMU.md) ve [Aşama 14 teslim raporu](evidence/STAGE14_FINAL_DELIVERY_2026-12-17.md). Kaynak teslimi ürün/yayın kabulü değildir.

# Windows kabulü · 1.3.29

**Güncel revizyon r441-cursor-continuation-03 için:** hedefli Linux/Python regresyonu 281 geçti, 1 PySide6 testi seçim dışı, 0 başarısız. Tauri native NSIS/MSI JSON5/TOML planı ve WebView2 fixedRuntime statik ön kontrolü sentetik fixture ile sınandı. Gerçek Windows Sandbox, canlı Qt, Cargo/Tauri derlemesi, NSIS/MSI, temiz Setup kurulumu veya gerçek yayın kabulü yapılmadı. Aşağıdaki Windows gözlemleri tarihsel r441-audit-06 kaydıdır; güncel revizyonun kabulü değildir.

**r441-audit-09:** Gerçek Windows kabulü çalıştırılmadı. Aşağıdaki başarılar önceki `r441-audit-06` kaynak revizyonuna aittir. Önceki deneysel Sandbox CLI korunuyor. Güncel revizyonda Tauri JSON5/TOML ve ortak durum/kanıt I/O kontrolleri Linux üzerinde sınandı. Yeni json5/tomlkit bağımlılıkları ile tam Setup, frozen ve imzalı kod katmanı geçişi açık. Bkz. SANDBOX_BUILD.md.

## Tarihsel Windows gözlemleri

|Kontrol|Sonuç|Sınır|
|---|---|---|
|build-windows.ps1 -Version 1.3.29|Geçti|PyInstaller dist klasörü, tek başına EXE dağıtılmamalı|
|PackPilot.exe --pilotage-smoke-test|Çıkış 0|Ayrı profil ve Qt offscreen, etkileşimli masaüstü açık|
|Node.js x64|Çalıştı|Electron kurulumu göstermez|
|Rust, MSVC 14.44, SDK 10.0.26100.0, .NET x64|Küçük hedefler geçti|Uygulama kurulum kabulü sayılmaz|
|Bağlantı koruması|Kısmi|Windows izinleriyle bazı testler atlandı|

## Doğrulanamayan kabul işlemleri

- Windows Sandbox başlatıcısı bulunmadı. WSB ayar üretimi gerçek VM çalıştırmaz. Ana makine testi izolasyon başarısı sayılmadı.
- Temiz Windows kurulumu, uygulama açılışı, kaldırma, eski sürümden yükseltme ve geri dönüş için ayrı kurulum ortamı yoktu. Sisteme kurulum yapılmadı.
- x86 ve ARM64 fiziksel veya sanal hedefleri yoktu. Çoklu kanal ve mimari yayımlanmadı.
- Gerçek sertifika, özel yayın anahtarı, ağ üzerinden CVE verisi, GitHub taslak/nihai yayın ve kurulu istemciye geçiş kullanılmadı. Gerçek yayın onayı yoktur.
- Uzun yükte donma, iptal sonrası alt süreçler, üç çalışma modunun tamamı ve her teknoloji için bağımsız kurulum gözlemlenmedi.
- İlk .NET SDK başlangıcında geliştirme sertifikası bildirimi görüldü. Kullanıcı deposu kontrolünde yeni localhost sertifikası saptanmadı. Sonraki probda otomatik sertifika üretimi kapatıldı. Herhangi bir sertifika silinmedi.
