# PackPilot — Teknoloji Destek Matrisi

<p align="center">
  <img alt="Ana teknoloji ailesi: 8" src="https://img.shields.io/badge/Ana%20teknoloji%20ailesi-8-2563EB?style=for-the-badge">
  <img alt="Kaynak analizi ailesi: 14" src="https://img.shields.io/badge/Kaynak%20analizi%20ailesi-14-0891B2?style=for-the-badge">
  <img alt="Hedef: Windows" src="https://img.shields.io/badge/Hedef-Windows-0078D4?style=for-the-badge&logoColor=white">
</p>

PackPilot, proje kaynaklarını inceleyen, uygun derleme ve test yöntemini belirleyen, Windows uygulamalarını ve tarayıcı eklentilerini teslimata hazırlayan bir paketleme aracıdır.

## Destek düzeyleri

| Durum | Anlamı |
|:---|:---|
| 🟢 **Derleme / paketleme** | Kaynak kodda ilgili derleme veya paketleme yolu bulunur. Proje ve ortam ön koşulları geçerlidir. |
| 🔵 **Koşullu / ortak motor** | Teknoloji tanınır. Uygun proje yapılandırması ve çalıştırılabilir Windows çıktısı varsa ana teknoloji ailesinin motoru kullanılabilir. |
| 🟣 **Arşiv çıktısı** | Özel derleme veya eklenti paketleme yolu bulunur. Çıktı arşiv, kütüphane ya da web paketi olabilir; tek başına Windows Setup anlamına gelmez. |
| 🟡 **Kaynak analizi** | Teknoloji ve yapılandırma okunabilir veya tanımlayıcılardan belirlenebilir. Ayrı bir otomatik derleme motoru bulunduğu anlamına gelmez. |

> [!IMPORTANT]
> Durumlar PackPilot kaynak kodundaki yetenekleri gösterir; her framework ve mimarinin gerçek bir uygulamada uçtan uca test edildiği veya yayıma hazır olduğu anlamına gelmez. Projenin bağımlılıkları, araç zinciri, derleme tarifi, hedef mimarisi ve çıktı doğrulaması ayrıca değerlendirilir.

## 1. Ana teknoloji aileleri

| Teknoloji ailesi | Ana derleme / paketleme yöntemi | Windows teslimatı* | Beyan edilen hedef mimariler |
|:---|:---|:---|:---|
| ![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white) | PyInstaller, Nuitka (portable) | EXE, uygulama klasörü, Setup | x86 · x64 |
| ![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=flat-square&logo=javascript&logoColor=black) ![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white) | Electron Builder, Electron Forge, npm | Portable uygulama, Setup, web derleme çıktısı | x86 · x64 · ARM64 |
| ![.NET](https://img.shields.io/badge/.NET-512BD4?style=flat-square&logo=dotnet&logoColor=white) | `dotnet publish` | EXE, yayın klasörü, Setup | x86 · x64 · ARM64 |
| ![Rust](https://img.shields.io/badge/Rust-CE422B?style=flat-square&logo=rust&logoColor=white) | Cargo, Tauri, özel Rust yolları | EXE, Setup, MSI/NSIS adayları, arşiv | x86 · x64 · ARM64 |
| ![C](https://img.shields.io/badge/C-A8B9CC?style=flat-square&logo=c&logoColor=black) ![C++](https://img.shields.io/badge/C%2B%2B-00599C?style=flat-square&logo=cplusplus&logoColor=white) | CMake, Meson, MSBuild | EXE, DLL, uygulama klasörü, Setup | x86 · x64 · ARM64 |
| ![Java](https://img.shields.io/badge/Java-E76F00?style=flat-square&logo=openjdk&logoColor=white) | Maven, Gradle, JDK, jpackage | JAR/WAR, uygulama imajı, uygun Setup | x64 · ARM64 |
| ![Go](https://img.shields.io/badge/Go-00ADD8?style=flat-square&logo=go&logoColor=white) | Go build, Wails, Fyne | EXE, portable, uygun Setup | x86 · x64 · ARM64 |
| ![Flutter](https://img.shields.io/badge/Flutter-02569B?style=flat-square&logo=flutter&logoColor=white) | Flutter Windows Desktop | EXE, uygulama klasörü, Setup | x64 · ARM64 |

\* Setup üretimi yalnızca uygun Windows uygulaması, gerekli araçlar ve geçerli teslimat planı için söz konusudur. Mimari listesi adaptör bildirimidir; her alt teknoloji için bağımsız doğrulama sonucu değildir.

**Ek paketleme yolları**

| Yol | Destek | Çıktı |
|:---|:---:|:---|
| ![Chrome](https://img.shields.io/badge/Chrome-4285F4?style=flat-square&logo=googlechrome&logoColor=white) ![Edge](https://img.shields.io/badge/Edge-0078D4?style=flat-square) ![Firefox](https://img.shields.io/badge/Firefox-FF7139?style=flat-square&logo=firefox&logoColor=white) Tarayıcı eklentileri (Chromium MV3 · Firefox MV2/MV3) | 🟣 | ZIP / XPI eklenti paketi |
| Projeye ait Windows PowerShell derleme tarifi | 🟢 | Onaylı tarifin ürettiği Windows çıktısı ve doğrulanabilen Setup |
| Inno Setup | 🟢 | Uygun Windows uygulaması için ortak Setup EXE yolu |

---

## 2. Teknolojiler ve alt teknolojiler

### ![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white) Python ekosistemi

| Alt teknoloji | Destek | Derleme, paketleme ve analiz kapsamı |
|:---|:---:|:---|
| PyInstaller OneFile | 🟢 | Tek dosyalı Windows EXE üretimi |
| PyInstaller OneDir | 🟢 | EXE ve bağımlılıklardan oluşan uygulama klasörü |
| PyInstaller `.spec` | 🟢 | Uygun kaynak tarifinden giriş noktası, veri ve bağımlılıklarla paketleme |
| Nuitka OneFile / Standalone | 🟢 | Açıkça seçilmiş uygun projelerde portable çıktısı |
| PySide6 | 🔵 | Qt masaüstü uygulaması, Qt eklentileri, kaynaklar ve DLL gereksinimleri |
| PyQt6 / PyQt5 | 🔵 | Qt arayüzleri ve Python paketleme yolu |
| Tkinter / CustomTkinter | 🔵 | Masaüstü GUI, uygulama giriş noktası ve kaynak dosyaları |
| Kivy | 🔵 | Windows uyumlu Python uygulama yolu; mobil build tarifi değildir |
| Flet | 🔵 | Windows uyumlu giriş noktası ve paketleme yapılandırması gerektiğinde |
| wxPython | 🔵 | Python üzerinden masaüstü GUI paketleme |
| FastAPI | 🟡 | API ve uygulama giriş noktası analizi; ayrı sunucu dağıtım motoru değildir |
| Django / Flask | 🟡 | Framework ve proje yapılandırması analizi |
| Streamlit | 🟡 | Uygulama/bağımlılık tanıma; otomatik web dağıtımı değildir |
| cx_Freeze / Briefcase | 🔵 | `generic_build_plan.py` aday derleme planları (`build_exe`, `briefcase build windows`) ve `planned_builder.py` çıktı bağlantıları eklendi |
| pip / venv / requirements | 🟢 | Python bağımlılıkları ve uygun izole derleme ortamı |
| Poetry / PDM / Hatch / uv / Rye | 🟡 | Paket yöneticisi, manifest ve bağımlılık bildirimlerini inceleme |
| Pipenv / Conda / Pixi | 🟡 | Kaynak ve ortam bildirimlerini belirleme |

### ![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?style=flat-square&logo=javascript&logoColor=black) ![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white) JavaScript / TypeScript ekosistemi

| Alt teknoloji | Destek | Derleme, paketleme ve analiz kapsamı |
|:---|:---:|:---|
| Electron | 🟢 | Windows masaüstü uygulama çıktısı, çalışma zamanı ve kaynaklar |
| Electron Builder | 🟢 | Yapılandırılmış Windows uygulama klasörü ve uygun ortak Setup |
| Electron Forge | 🟢 | Windows paketleme ve uygulama klasörü |
| Next.js + Electron | 🟢 | Tanınan proje yerleşiminde özel masaüstü adaptörü |
| Node.js | 🔵 | Uygun npm kilit dosyası ve derleme betiğiyle kaynak derlemesi |
| TypeScript | 🔵 | Projenin typecheck/derleme betikleri üzerinden doğrulama ve derleme |
| React | 🔵 | Uygun npm/web derlemesi veya Electron ön yüzü |
| Vue | 🔵 | Uygun npm/web derlemesi veya Electron ön yüzü |
| Angular | 🔵 | Uygun npm/web derlemesi veya Electron ön yüzü |
| Svelte | 🔵 | Tanınan ekosistem; geçerli npm/Electron tarifi üzerinden |
| Vite | 🔵 | Uygun proje betikleri üzerinden ön yüz derlemesi |
| Webpack | 🔵 | Uygun proje betikleri üzerinden JavaScript paketleme |
| Next.js | 🔵 | Uygun proje betikleri üzerinden web derlemesi; tek başına masaüstü EXE değildir |
| npm | 🟢 | `package-lock.json` ve uygun betiklerle bağımlılık/derleme yolu |
| pnpm / Yarn / Bun | 🔵 | Uygun kilit dosyalarıyla Electron portable ve genel `node`/web `--frozen-lockfile` + `run build` aday planları |
| Yerel Node modülleri (.node) | 🔵 | İlgili masaüstü paketinin çalışma zamanı bağımlılıkları |
| Chrome / Edge — Manifest V3 | 🟣 | Manifest ve başvurulan kaynakların denetimi, ZIP eklenti paketi |
| Manifest V2 | 🟡 | Kaynak tanıma; mevcut eklenti paketleme yolu Manifest V3 gerektirir |

### ![.NET](https://img.shields.io/badge/.NET-512BD4?style=flat-square&logo=dotnet&logoColor=white) .NET / C# ekosistemi

| Alt teknoloji | Destek | Derleme, paketleme ve analiz kapsamı |
|:---|:---:|:---|
| C# / .NET projesi | 🟢 | Uygun `.csproj` seçimi ve `dotnet publish` |
| Windows Forms (WinForms) | 🟢 | Uygun Windows hedefiyle masaüstü yayın çıktısı |
| WPF | 🟢 | Uygun Windows hedefiyle masaüstü yayın çıktısı |
| .NET Console | 🔵 | Windows'ta çalıştırılabilir EXE üretilebilen yayın tarifi |
| Avalonia UI | 🔵 | Uygun masaüstü hedefi ve yayın ayarları |
| .NET MAUI | 🔵 | Windows hedefi uygun olduğunda; mobil paketleme kapsamı değildir |
| Framework-dependent | 🔵 | Uygun yayın yapılandırması ve hedef makinedeki .NET çalışma zamanı |
| Self-contained / Single-file | 🔵 | Proje ve hedef çalışma zamanı tarafından desteklenen yayın seçenekleri |
| Native AOT | 🔵 | Uygun proje, SDK, hedef ve derleyici yapılandırmasına bağlı |
| NuGet | 🔵 | .NET bağımlılıkları ve yerel DLL gereksinimleri |
| ASP.NET Core | 🟡 | Web projesi ve bağımlılık bildirimi analizi |
| Blazor / Blazor WebAssembly / Razor | 🟡 | Web uygulaması ve proje yapılandırması tespiti |
| Worker Service | 🟡 | Hizmet türü tespiti; otomatik Windows hizmeti kurulumu değildir |
| Windows App SDK / WinUI | 🟡 | Proje ve SDK tanıma; ayrı MSIX üretim garantisi yoktur |
| F# / Visual Basic .NET | 🔵 | `.fsproj` ve `.vbproj` algılama ve `dotnet publish` aday planı eklendi |

### ![Rust](https://img.shields.io/badge/Rust-CE422B?style=flat-square&logo=rust&logoColor=white) Rust ekosistemi

| Alt teknoloji | Destek | Derleme, paketleme ve analiz kapsamı |
|:---|:---:|:---|
| Cargo | 🟢 | Kilit dosyası, uygun ikili hedef ve release derlemesi |
| Cargo Workspace | 🟢 | Uygun çalışma alanı ve seçilebilir ikili hedef |
| Tauri 1 / Tauri 2 | 🟢 | Windows uygulama derlemesi, ön yüz, kaynaklar, WebView2 ve yan süreç yapılandırması |
| Tauri NSIS / MSI | 🟣 | Açıkça seçilen uygun yerel bundle tarifiyle paket adayı arşivi |
| Rust + Electron | 🟢 | Desteklenen hibrit proje ve onaylı ortak Inno Setup yolu |
| Slint | 🔵 | Uygun Cargo Windows ikilisi üzerinden masaüstü çıktı |
| egui / eframe | 🔵 | Uygun Cargo Windows ikilisi üzerinden masaüstü çıktı |
| Iced | 🔵 | Uygun Cargo Windows ikilisi üzerinden masaüstü çıktı |
| Dioxus Desktop | 🔵 | Uygun Cargo Windows ikilisi üzerinden |
| GTK4 / FLTK | 🔵 | Windows uyumlu Cargo ikilisi ve yerel çalışma zamanı bağımlılıkları |
| Wry / winit / Tao | 🔵 | Uygun Cargo masaüstü ikilisi ve bağımlılıkları |
| Bevy | 🔵 | Uygun Cargo Windows ikilisi; genel oyun motoru dışa aktarma değildir |
| Tokio | 🔵 | Uygun Windows Rust ikilisi ve asenkron çalışma zamanı |
| Actix Web / Axum / Rocket | 🔵 | Uygun çalıştırılabilir Cargo hedefi; otomatik sunucu yayını değildir |
| Windows API bağlayıcıları | 🔵 | Windows hedefiyle derlenebilir Cargo projesi |
| DLL / FFI | 🟣 | Açıkça tanımlanmış kütüphane hedefi ve çıktı arşivi |
| WebAssembly (WASM) | 🟣 | Uygun WASM hedefi ve çıktılarının arşivlenmesi |
| Yew / Trunk | 🟣 | Seçilmiş Trunk web derleme tarifi |
| Dioxus Web | 🟣 | Seçilmiş web derleme ve arşiv yolu |
| Leptos | 🟣 | Seçilmiş SSR derleme ve sunucu çıktı arşivi |
| PyO3 / Maturin | 🟣 | Uygun Python wheel derleme ve arşiv yolu |
| NAPI-RS / Neon | 🟣 | Uygun Node.js yerel modül derleme ve arşiv yolu |

### ![C++](https://img.shields.io/badge/C%20%2F%20C%2B%2B-00599C?style=flat-square&logo=cplusplus&logoColor=white) C / C++ ekosistemi

| Alt teknoloji | Destek | Derleme, paketleme ve analiz kapsamı |
|:---|:---:|:---|
| CMake | 🟢 | Uygun proje yapılandırması ve Release hedefi |
| Meson | 🟢 | Meson yapılandırması ve derleme çıktısı |
| MSBuild / Visual Studio | 🟢 | Tekil çözüm veya proje üzerinden Release derlemesi; genel MSBuild yolunda x64 hedefi |
| Win32 | 🔵 | Uygun C/C++ aracından Windows EXE / DLL |
| Qt C++ / QML | 🔵 | Uygun derleme tarifi ve Qt çalışma zamanı/eklenti kaynakları |
| wxWidgets | 🔵 | Uygun CMake veya desteklenen C/C++ derleme tarifi |
| Ninja | 🔵 | Desteklenen üst derleme sistemi tarafından kullanılması koşuluyla |
| vcpkg / Conan | 🟡 | Paket ve bağımlılık bildirimlerini tanıma |
| qmake (`.pro`) | 🔵 | Tekil `.pro` algılama ve `qmake` aday derleme planı eklendi (`qmake-build`) |
| Makefile / Autotools | 🟡 | Derleme sistemi ve kaynak işaretlerini tanıma |

### ![Java](https://img.shields.io/badge/JVM%20%2F%20Java-E76F00?style=flat-square&logo=openjdk&logoColor=white) Java / JVM ekosistemi

| Alt teknoloji | Destek | Derleme, paketleme ve analiz kapsamı |
|:---|:---:|:---|
| Java / JDK | 🟢 | Açık Java kaynak dizini ve ana sınıfla yapılandırılmış derleme |
| Maven | 🟢 | `pom.xml` ve paketleme hedefi, JAR/WAR çıktısı |
| Gradle | 🟢 | Uygun Gradle projesi ve build hedefi |
| jpackage | 🟢 | Uygun ana JAR ve Windows JDK ile uygulama imajı |
| JAR | 🟣 | Java uygulama/kütüphane çıktısı |
| WAR | 🟣 | Maven/Gradle web arşivi; Windows Setup değildir |
| JavaFX / Swing | 🔵 | Uygun JVM masaüstü tarifi ve paketlenebilir çalışma zamanı |
| jlink / gömülü JRE | 🔵 | Uygun JVM dağıtım ve çalışma zamanı yapılandırması |
| Kotlin | 🟡 | JVM dil ve Gradle proje yapılandırmasının tespiti |
| Compose Multiplatform | 🟡 | Framework ve proje bildirimleri |
| Spring Boot | 🟡 | Sunucu uygulaması ve bağımlılık bilgisi |
| Android Gradle Plugin | 🟡 | Android proje bildirimi; APK/AAB üretim motoru değildir |
| JUnit / TestNG / Mockito | 🟡 | Test bağımlılıklarının tanınması; testler uygun Maven/Gradle hedefinden çalıştırılır |

### ![Go](https://img.shields.io/badge/Go-00ADD8?style=flat-square&logo=go&logoColor=white) Go ekosistemi

| Alt teknoloji | Destek | Derleme, paketleme ve analiz kapsamı |
|:---|:---:|:---|
| Standart Go | 🟢 | `go build -trimpath` ile uygun Windows ikilisi |
| Go Modules | 🟢 | `go.mod` ve proje bağımlılıkları |
| Wails | 🟢 | Tanınan projede özel portable derleme yolu; WebView2 bağımlılığı |
| Fyne | 🟢 | Tanınan projede Windows GUI portable derleme yolu |
| CGO | 🔵 | Uyumlu C derleyicisi, hedef mimari ve gerekli DLL'lerle |

### ![Flutter](https://img.shields.io/badge/Flutter-02569B?style=flat-square&logo=flutter&logoColor=white) Flutter / Dart ekosistemi

| Alt teknoloji | Destek | Derleme, paketleme ve analiz kapsamı |
|:---|:---:|:---|
| Flutter Windows Desktop | 🟢 | Uygun `pubspec.yaml` ve `windows/` ile Release derlemesi |
| Dart | 🔵 | Flutter projesinin Dart kaynakları ve bağımlılıkları |
| Flutter Windows eklentileri | 🔵 | Uyumlu yerel eklentiler, DLL ve çalışma zamanı dosyaları |
| Flutter assets / fonts | 🔵 | Uygulama veri ve kaynak klasörleri |
| Flutter Android / iOS | 🟡 | Platform dizinleri ve proje yapılandırmasının tespiti |
| Flutter macOS / Linux / Web | 🟡 | Platform hedeflerinin tespiti; bu matrisin Windows derleme yolu dışında |

---

## 3. Tarayıcı eklentileri

| Teknoloji / özellik | Destek | Kapsam |
|:---|:---:|:---|
| Chrome / Edge / uyumlu Chromium kaynakları | 🟣 | `Chrome / Edge Eklentisi + Manifest V3` etiketiyle ZIP hazırlama |
| Firefox WebExtension kaynakları (`gecko.id`) | 🟣 | `Firefox Eklentisi + Manifest V2 / V3` etiketiyle XPI doğrulama ve paketleme |
| Manifest V3 (`manifest.json`) | 🟣 | Manifest sürümü, uygulama sürümü ve kaynak başvurularının denetimi |
| HTML / CSS / JavaScript / ES Modules | 🟣 | Paket kaynakları |
| Görseller / fontlar / WASM | 🟣 | Uyumlu eklenti kaynak dosyaları |
| Yerelleştirme (`_locales`) | 🟣 | Dil mesaj dosyaları |
| Manifest V2 ve diğer tarayıcı bildirimleri | 🟡 / 🟣 | Chromium MV2 reddedilir; Firefox (`browser_specific_settings.gecko.id`) XPI manifest doğrulama sözleşmesi `extension_and_web.py` içinde eklendi |

Tarayıcı mağazalarına otomatik yükleme veya mağaza onayı bu tablonun kapsamına girmez.

## 4. Kaynak analizi kapsamı

PackPilot'un kaynak analizi sekiz ana derleme ailesini de kapsayan **14 aile** üzerinden yapılır. Aşağıdaki ek alanlarda teknoloji ve proje bildirimlerinin incelenmesi, bağımsız bir Windows derleme veya kurulum adaptörü bulunduğu anlamına gelmez.

| Analiz ailesi | Tanınan teknolojiler / işaretler | Destek |
|:---|:---|:---:|
| ![Swift](https://img.shields.io/badge/Apple-F05138?style=flat-square&logo=swift&logoColor=white) Apple | Swift, Objective-C, Swift Package Manager, Xcode proje işaretleri, Info.plist | 🟡 |
| ![Android](https://img.shields.io/badge/Mobil-3DDC84?style=flat-square&logo=android&logoColor=black) Mobil | Android, iOS, React Native, Expo, Capacitor, Ionic | 🟡 |
| ![Web](https://img.shields.io/badge/Web-1572B6?style=flat-square&logo=html5&logoColor=white) Web | PWA, web manifestleri, Service Worker, SSR/SSG, WebAssembly bildirimleri | 🟡 |
| ![Unity](https://img.shields.io/badge/Oyun-222222?style=flat-square&logo=unity&logoColor=white) Oyun | Unity, Godot, Unreal Engine, GameMaker (`detect_project` → `generic_build_plan` → `planned_builder` `game-export` bağlantısı hazır; Godot 4.8 CLI doğrulandı) | 🔵 |
| ![Extension](https://img.shields.io/badge/Eklentiler-6366F1?style=flat-square) Eklentiler | Tarayıcı manifesti ve paket kaynakları; Chromium MV3 (`.zip`) ve Firefox (`.xpi`) doğrulama/arşiv yolu | 🟣 |
| ![Other](https://img.shields.io/badge/Di%C4%9Fer-64748B?style=flat-square) Diğer | PHP, Ruby, Zig, Elixir, Delphi, Lazarus, Haskell, Lua (`detect_project` → `test_recipes` → `generic_build_plan` → `candidate_validation` → `planned_builder` hattına bağlı; Zig, Lazarus/FPC, PHP, Ruby, Elixir smoke **PASS**) | 🟢 / 🔵 |
| Diğer proje işaretleri | Nim (`.nimble`) — hattına bağlı, `--cc:vcc` + MSVC ile `hello.exe` smoke **PASS** | 🟢 |

Android APK/AAB, iOS IPA, macOS DMG veya Unity/Godot/Unreal dışa aktarma desteği bu analiz listesinden çıkarılamaz.

## 5. Test ve doğrulama stratejileri

| Teknoloji | Adaptörde tanımlanan varsayılan test stratejisi | Derleme için başlıca araçlar |
|:---|:---|:---|
| Python | pytest, unittest, başlangıç doğrulaması | Python, seçilen Python paketleyicisi |
| JavaScript / TypeScript | npm test, typecheck, build doğrulaması | Node.js, npm veya uygun Electron paket yöneticisi |
| .NET | `dotnet test -c Release` | .NET SDK |
| Rust | `cargo test --locked`, uygun Tauri ön yüz testleri | Cargo, rustc, gerekli Windows hedef araçları |
| C / C++ | CTest veya proje test hedefi | CMake, Meson, MSBuild ve uygun derleyici |
| Java | Maven veya Gradle test hedefi | JDK, Maven/Gradle, gerektiğinde jpackage |
| Go | `go test ./...` | Go ve gerekiyorsa CGO/Wails araçları |
| Flutter | `flutter test` | Flutter SDK, Dart, uygun Visual Studio C++ araçları |
| Tarayıcı eklentisi | Manifest ve başvurulan kaynakların doğrulanması | Geçerli eklenti kaynakları |

## 6. Teslimat biçimleri

| Çıktı | Kullanım | Destekli yol |
|:---|:---|:---|
| **EXE** | Yerel Windows çalıştırılabilir dosyası | Python, .NET, Rust, C/C++, Go ve uygun diğer masaüstü dağıtımları |
| **Portable klasör / arşiv** | Uygulama ile gerekli kaynakların dağıtımı | Uygun Windows adaptörleri |
| **Setup EXE** | Windows kurulum paketi | Inno Setup veya uygun, onaylı kaynak derleme tarifi |
| **NSIS / MSI** | Tauri'nin yerel bundle çıktısı | Seçilmiş özel Tauri yolu, paket adayı |
| **JAR / WAR** | JVM derleme çıktısı | Java |
| **ZIP / XPI** | Tarayıcı eklentisi veya özel çıktı arşivi | Chromium MV3 (`ZIP`), Firefox MV2/MV3 (`XPI`), uygun arşiv/portable yolları |
| **DLL / WASM / Wheel / .node** | Kütüphane ve modül dağıtımı | Uygun özel Rust hedefleri |
| **Web derleme çıktısı** | Statik veya framework derleme ürünleri | Uygun npm veya özel Rust web tarifleri |
| **MSIX / WiX bildirimleri** | Projeye ait paketleme yapılandırmaları | 🟡 Kaynak analizi; genel bağımsız kurulum üretimi değildir |

### Uçtan uca kabul

| Kontrol | Amaç |
|:---|:---|
| Kaynak ve yapılandırma incelemesi | Gerçek teknoloji, alt teknoloji, hedef ve giriş noktalarının belirlenmesi |
| Araç zinciri ve bağımlılıklar | Uygun derleyici, SDK, paket yöneticisi ve yerel çalışma zamanı |
| Proje testleri | Seçilen test sözleşmesine göre kaynak doğrulaması |
| Derleme ve çıktı denetimi | Beklenen çalıştırılabilir dosya veya diğer artefaktın üretilmesi |
| Windows teslimat kabulü | Uygulanabildiğinde portable, temiz kurulum, açılış, kaldırma, güncelleme ve imza denetimleri |

> Bu matris bir yetenek kataloğudur. Bir projenin yayıma uygunluğu, ilgili mimari ve çıktı için alınan gerçek kabul sonuçlarına göre belirlenir.

---

## Kaynak kodda ilgili bileşenler

| Bileşen | Kaynak |
|:---|:---|
| Ana teknoloji adaptörlerinin bildirimi | [Adaptör kayıt defteri](../packpilot_core/adapters/registry.py) |
| Genel derleme planları | [Generic Build Plan](../packpilot_core/modules/generic_build_plan.py) |
| Python ve eklenti paketleme | [Python Builder](../packpilot_core/adapters/python_builder.py) |
| Rust Windows derleme | [Rust Windows Adapter](../packpilot_core/modules/rust_windows_adapter.py) |
| Özel Rust hedefleri | [Rust Special Adapter](../packpilot_core/modules/rust_special_adapter.py) |
| Kaynağa ait Windows tarifi | [Source Windows Recipe](../packpilot_core/modules/source_windows_recipe.py) |
| Kaynak analizi ailesi kapsamı | [Family Coverage](../packpilot_core/modules/source_intelligence_family_coverage.py) |
| Kaynak analizi sözleşmeleri | [Family Contracts](../packpilot_core/modules/source_intelligence_family_contracts.py) |
| Ortak adaptör aşama ve envanter sözleşmesi | [Adapter Contract](../packpilot_core/adapters/contract.py) |
| Tarayıcı eklentisi (MV3/XPI) ve Web/PWA/SSR/SSG sözleşmeleri | [Extension & Web Adapter](../packpilot_core/adapters/extension_and_web.py) |
| Satır içi SVG teknoloji ve alt teknoloji rozetleri | [Technology Icons](../packpilot_core/ui/technology_icons.py) |
| Mobil, Apple ve oyun motoru adaptör sözleşmeleri | [Platform & Game Adapter](../packpilot_core/adapters/platform_and_game.py) |
| Diğer diller (PHP, Ruby, Zig, Elixir, Delphi, Lazarus, Haskell, Lua, Nim) | [Other Languages Adapter](../packpilot_core/adapters/other_languages.py) |
| Çoklu aile test keşfi ve ön kontrol | [Test Recipes](../src/packaging/test_recipes.py) · [Candidate Validation](../src/signing/candidate_validation.py) |
| İşlem günlüğü aşama ve ilerleme | [Operation Stages](../packpilot_core/modules/operation_stages.py) · [Overall Progress](../packpilot_core/modules/overall_progress.py) · [Build Log Progress](../packpilot_core/modules/build_log_progress.py) |
| Mimari bazında kabul | [Acceptance Registry](../packpilot_core/services/acceptance_registry.py) |

<p align="center">
  <b>PackPilot</b> · Teknoloji tanıma · Derleme · Test · Windows paketleme
</p>

