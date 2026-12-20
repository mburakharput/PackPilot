> **Güncel kaynak adayı: `r441-stage14-source-delivery-2026-12-17` (uygulama 1.3.29).** Geçerli durum ve kabul sınırları: [GELISTIRME_DURUMU.md](GELISTIRME_DURUMU.md) ve [Aşama 14 teslim raporu](evidence/STAGE14_FINAL_DELIVERY_2026-12-17.md). Kaynak teslimi ürün/yayın kabulü değildir.

# Teknoloji desteği

1 tanıma, 2 yapı analizi, 3 test tarifi, 4 derleme tarifi, 5 paketleme yolu, 6 Windows uygulama derlemesi, 7 temiz kurulum, 8 güvenli yayın ve güncelleme. İlk beş sütun kod kapsamıdır. K proje tarifine bağlıdır. ? bu çalışmada doğrulanmadı. Aşağıdaki tablo kabul kaydı oluşturmaz.

|Aile|1|2|3|4|5|6|7|8|Kapsam|
|---|---|---|---|---|---|---|---|---|---|
|Python masaüstü|Var|Var|K|K|Var|PackPilot x64|?|?|PyInstaller|
|Electron|Var|Var|K|K|Var|?|?|?|Builder, Forge|
|Node.js|Var|Var|K|K|K|?|?|?|Çalışma zamanı doğrulandı|
|.NET|Var|Var|K|K|Var|?|?|?|dotnet publish|
|Rust/Cargo/Tauri|Var|Var|K|K|Var|?|?|?|Cargo, Tauri paketleyici|
|Diğer Rust|K|K|K|K|K|?|?|?|DLL ve WASM bağımsız kurulum sayılmaz|
|C/C++|Var|K|K|K|K|?|?|?|MSVC küçük hedef|
|Qt|K|K|K|K|K|PySide6|?|?|Diğer Qt yolları açık|
|Java|Var|K|K|K|K|?|?|?|jpackage, JAR|
|Go|Var|K|K|K|K|?|?|?|go build|
|Flutter|Var|K|K|K|K|?|?|?|Windows klasörü|
|Karma|K|K|K|K|K|?|?|?|Bileşen eşlemesi gerekli|

Kaynaklar arasında packpilot_core/adapters/registry.py ve dependency_graph.py bulunur. Mevcut TechnologyCapability modelindeki 3–6 alanları araç hazırlığı, test, derleme ve paket doğrulamasıdır. Bu tablonun tarif sütunlarıyla aynı anlama gelmez. Adaptör sürümü, işletim sistemi, mimari ve araç zincirine bağlı tam kabul sicili henüz yoktur.

## r441-cursor-continuation-03 · Rust/Tauri

JSON/JSON5/TOML kaynak yapılandırmaları için ortak sürüm hazırlama korunur. Native NSIS/MSI planı JSON5/TOML formatlarını da kabul eder; JSON5/TOML parser Cargo feature'ları hem `tauri` hem `tauri-build` üzerinde kontrol edilir. TOML kebab-case Tauri alanları normalize edilir. Native bundle `resources` ve `externalBin` yolları, triple adındaki sidecar PE mimarisi ve WebView2 fixedRuntime temel dosya/PE yapısı ön kontrol edilir. Bu geliştirmeler kaynak planı ve sentetik test kapsamıdır; gerçek Windows Cargo/Tauri/NSIS/MSI/WebView2 kurulumu yapılmadı. Aşama 5 kısmi kalır.
