## 1.3.29 · r441-audit-06

managed_lease ve execution_engine.require_local_evidence aşama öncesi denetimi paylaşır. generic_job_evidence ve job_review genel teslimi yeniden kontrol eder. Tam mod eşliği henüz kabul edilmedi.

# PackPilot Mimari, Modül Sahipliği ve Teknoloji Desteği


---

# PackPilot Mimarisi (`r439`)

PackPilot, kök uyumluluk modüllerini koruyarak `packpilot_core` altında katmanlı, tipli ve döngüsüz bir paket mimarisine sahiptir:

- **Core (`packpilot_core/`)**: `errors.py` (ortak hata hiyerarşisi), `models.py` (tipli veri modelleri), `storage.py` (atomik, bağlantı korumalı, süreçler arası kilitli depolama), `managed_lease.py`, `managed_workflow.py`, `workflow_evidence.py`.
- **Adapters (`packpilot_core/adapters/`)**: `registry.py` — 8 teknoloji ailesi ve 8 seviyeli kanıt tabanlı yeterlilik matrisi.
- **Services (`packpilot_core/services/`)**:
  - `execution_engine.py`: Uzman Modu, Otomatik Mod ve Yayın Merkezi için tek 8 aşamalı yürütme, kesinti kurtarma, haricî EXE imza bağlama ve uzak GitHub mutabakat motoru.
  - `dependency_graph.py`: 15 rollü tipli statik/transitif/runtime proje bağımlılık haritası.
  - `security_service.py`: Gizli anahtar taraması, Ed25519 anahtar rotasyon kanıtı, Windows ACL, Authenticode SignTool, CycloneDX 1.5 / SPDX 2.3 SBOM ve Windows Sandbox `.wsb` izole derleme politikası.
  - `build_cache.py`: 13+ ekosistemli bileşik SHA-256 anahtarlı, kotalı ve bütünlük doğrulamalı akıllı derleme önbelleği.
  - `toolchain_center.py`: 20+ araç/SDK keşfi, sürüm ve sağlık probu, x86/x64/ARM64 mimari uyumluluğu.
  - `test_center_service.py`: 10 kategorili Test Merkezi, başarısız tekrar çalıştırma ve JSON/Markdown rapor dışa aktarımı.
  - `release_manager.py`: SemVer önerisi, doğrulanmış commit changelog, yayın öncesi kontrol listesi, çoklu mimari/kanal ve dinamik depo-ID çözümleme.
- **Infrastructure (`packpilot_core/infrastructure/`)**: `process_manager.py` (süreç ağacı ve dosya kilitleri).
- **UI (`packpilot_core/ui/`)**: `presenters.py` (Qt'den bağımsız Türkçe sunucu biçimlendiricileri).

## İmzalı Kod Katmanı Uyumluluğu
`packpilot_core` paketi `signed_code_overlay.PACKAGE_ROOTS` içinde tanımlıdır. Şema 2 imzalı kod arşivi için en az `1.3.25` tam Setup tabanı zorunludur (`PACKAGE_MIN_RUNTIME = '1.3.25'`); `1.3.24` kurulu uygulamalara şema 2 güncelleme uygulanması engellenir.

---

# PackPilot Modül Sahiplik Haritası (`MODULE_OWNERSHIP.md`)

Bu harita, `packpilot_core/` altındaki yeni katmanlı mimarinin sorumluluklarını ve geriye uyumluluk için korunan kök modülleri özetler.

| Katman | Modül | Sorumluluk |
|---|---|---|
| **Core** | `packpilot_core/errors.py` | Ortak tipli hata hiyerarşisi |
| **Core** | `packpilot_core/models.py` | Tipli immutable veri modelleri |
| **Core** | `packpilot_core/storage.py` | Atomik, kilitli ve bağlantı korumalı depolama |
| **Core** | `packpilot_core/managed_lease.py` | Süreçler arası işlem kilidi ve `generic-build:*` yerel kurtarma |
| **Core** | `packpilot_core/managed_workflow.py` | Yönetilen iş akışı yardımcıları |
| **Core** | `packpilot_core/workflow_evidence.py` | Aşama kanıt doğrulama çekirdeği |
| **Adapters** | `packpilot_core/adapters/registry.py` | 8 teknoloji ailesi ve 8 seviyeli yeterlilik matrisi |
| **Adapters** | `packpilot_core/adapters/python_contract_gen.py` | Git diff analizi ve Python/Qt sözleşme testi üretimi (`generic_exe.py`'den ayrıştırıldı) |
| **Adapters** | `packpilot_core/adapters/python_builder.py` | Python/PyInstaller/startup-check ve eklenti derleme motoru (`generic_exe.py`'den ayrıştırıldı) |
| **Adapters** | `packpilot_core/adapters/planned_builder.py` | Çok teknolojili planlı derleme ve yönetilen ön-test akışı (`generic_exe.py`'den ayrıştırıldı) |
| **Services** | `packpilot_core/services/execution_engine.py` | 8 aşamalı ortak durum makinesi, kurtarma ve uzak GitHub mutabakatı |
| **Services** | `packpilot_core/services/source_archive_service.py` | ZIP/arşiv doğrulama, güvenli açma ve proje önizleme (`generic_exe.py`'den ayrıştırıldı) |
| **Services** | `packpilot_core/services/dependency_graph.py` | 15 rollü tipli statik/transitif/runtime proje bağımlılık haritası |
| **Services** | `packpilot_core/services/security_service.py` | Gizli bilgi taraması, opt-in CVE, SBOM (CycloneDX/SPDX), Ed25519 rotasyon, ACL, Authenticode, Windows Sandbox |
| **Services** | `packpilot_core/services/build_cache.py` | 17 ekosistemli bileşik SHA-256 akıllı derleme önbelleği |
| **Services** | `packpilot_core/services/toolchain_center.py` | 23 araç/SDK sağlık probu ve x86/x64/ARM64 mimari uyumluluğu |
| **Services** | `packpilot_core/services/test_center_service.py` | 10 kategorili Test Merkezi keşfi, başarısız tekrar çalıştırma ve rapor dışa aktarımı |
| **Services** | `packpilot_core/services/release_manager.py` | SemVer, changelog, yayın ön kontrol listesi, çoklu mimari/kanal, depo-ID çözümleme |
| **Infrastructure** | `packpilot_core/infrastructure/process_manager.py` | İzlenen alt süreç ağacı ve dosya kilit cephesi |
| **UI** | `packpilot_core/ui/background_workers.py` | Arka plan Qt iş parçacıkları (`main.py`'den ayrıştırıldı) |
| **UI** | `packpilot_core/ui/automatic_mode_mixin.py` | Otomatik Mod akışı, sürükle-bırak ve teslimat zinciri (`main.py`'den ayrıştırıldı) |
| **UI** | `packpilot_core/ui/journal_progress_mixin.py` | İşlem günlüğü, canlı log, ilerleme çubuğu ve durum göstergeleri (`main.py`'den ayrıştırıldı) |
| **UI** | `packpilot_core/ui/settings_github_mixin.py` | Ayarlar, GitHub oturum/durum, tema, araçlar, önbellek ve yayıncı (`main.py`'den ayrıştırıldı) |
| **UI** | `packpilot_core/ui/expert_source_mixin.py` | Uzman Mod aşamaları, kaynak seçimi, tarif, profil ve çalışma alanı (`main.py`'den ayrıştırıldı) |
| **UI** | `packpilot_core/ui/signing_actions_mixin.py` | Ed25519 anahtar yönetimi ve harici/Authenticode imzalama (`main.py`'den ayrıştırıldı) |
| **UI** | `packpilot_core/ui/release_center_tabs_mixin.py` | Yayın Merkezi sekme ve bölüm oluşturucuları (`release_center_panel.py`'den ayrıştırıldı) |
| **UI** | `packpilot_core/ui/release_center_source_mixin.py` | Yayın Merkezi kaynak karşılaştırma, PR/eşitleme, güvenlik ve SBOM (`release_center_panel.py`'den ayrıştırıldı) |
| **UI** | `packpilot_core/ui/stage_chrome.py` | 8 aşama tanımları ve DPI uyumlu aşama bileşenleri (`expert_stage_layout.py`'den ayrıştırıldı) |
| **UI** | `packpilot_core/ui/engineering_center_panel.py` | Canlı PySide6 Mühendislik Merkezi paneli (Önbellek, SDK, `QTreeWidget` Bağımlılık Haritası, SBOM, Test Envanteri) |
| **UI** | `packpilot_core/ui/presenters.py` | Qt'den bağımsız Türkçe sunucu biçimlendiricileri |

## Büyük Monolit Ayrıştırma Özeti
- `main.py`: **5.730 → 2.364 satır** (%58,7 küçülme — 3.366 satır 6 `packpilot_core/ui/` modülüne taşındı)
- `release_center_panel.py`: **3.290 → 1.046 satır** (%68,2 küçülme — 2.244 satır 2 `packpilot_core/ui/` modülüne taşındı)
- `generic_exe.py`: **2.490 → 1.055 satır** (%57,6 küçülme — 1.435 satır 4 `packpilot_core/` modülüne taşındı)
- `expert_stage_layout.py`: **1.710 → 1.564 satır** (%8,5 küçülme — aşama tanımları ve DPI bileşenleri `packpilot_core/ui/stage_chrome.py` modülüne taşındı)
- **Toplam ayrıştırılan kod**: **~7.191 satır** monolitik kök dosyalardan temiz `packpilot_core/` modüllerine taşındı.

## Kök Uyumluluk Katmanı
`main.py`, `generic_exe.py`, `expert_stage_layout.py`, `release_center_panel.py` ve mevcut CLI/test kök modülleri, 800+ mevcut test ve `1.3.24` uyumluluğu için re-export cephesi olarak korunmaktadır. Yeni geliştirmeler doğrudan `packpilot_core/` alt paketlerine eklenir.

---

# Teknoloji Desteği ve 8 Seviyeli Yeterlilik Matrisi

PackPilot, teknoloji algılamasını (Seviye 1) asla derleme, kurulum veya yayın kanıtı olarak kabul etmez.

| Teknoloji | Ekosistemler | Paketleme / Portable EXE | Desteklenen Mimariler |
|---|---|---|---|
| **Python** | PyInstaller, Nuitka, cx_Freeze, Briefcase, PySide6, PyQt, Tkinter | OneFile/OneDir Portable EXE + Inno Setup | x64, x86 |
| **JS / TS / Electron** | npm, pnpm, Yarn, Bun, Vite, React, Vue, Angular, Svelte, Next.js, Node, Electron Builder/Forge | Unpacked Portable + Inno Setup | x64, x86, arm64 |
| **.NET / C#** | WinForms, WPF, Avalonia, MAUI, Console, Native AOT, Single-File | `dotnet publish -c Release` (SingleFile / Folder) + Inno Setup | x86, x64, arm64 |
| **Rust / Cargo / Tauri** | Cargo, Workspace, Tauri 1-2, Slint, egui, Iced, Dioxus, GTK4, FLTK, Wry, Bevy, Actix, Axum, Rocket, Tokio, DLL/FFI, WASM, Yew/Trunk, Leptos, PyO3, NAPI/Neon, Rust+Electron | Cargo Release Binary + Tauri Portable (kurulumsuz, WebView2 denetimli) + Inno Setup / NSIS / MSI | x64, x86, arm64 |
| **C / C++** | CMake, Meson, MSBuild, Visual Studio, Ninja, vcpkg, Conan, Qt C++/QML, Win32 | Release EXE + DLL Portable + Inno Setup | x86, x64, arm64 |
| **Java** | Maven, Gradle, JavaFX, Swing, JAR, jlink, jpackage | jpackage app-image Portable + Inno Setup | x64, arm64 |
| **Go** | Standard Go, Wails, Fyne, CGO | `go build -trimpath` Portable EXE + Inno Setup | x64, x86, arm64 |
| **Flutter** | Flutter Windows Desktop, Dart | `flutter build windows --release` Portable + Inno Setup | x64, arm64 |

---

# PackPilot Sürüm Geçişi (`MIGRATION.md`)
- **Güncel Kaynak Sürümü:** `1.3.29` (`r441-engineering-final`).
- **Kurulu Windows Tabanı (`1.3.28`):** Mevcut kurulu `1.3.28` Windows sürümü `signed_code_overlay.PACKAGE_MIN_RUNTIME = '1.3.25'` koşulunu doğal olarak karşılar; Şema 2 (`packpilot_core/`) imzalı kod katmanı, yeni modüler mimari ve Portable EXE desteği doğrudan desteklenir.
- **Eski `1.3.24` ve Altı Kurulum Koruması:** `PACKAGE_MIN_RUNTIME = '1.3.25'` güvenlik sınırı korunur; eski `1.3.24` istemcilerine uyumsuz Şema 2 kod güncellemesi uygulanmaz.
- Önceki ayarlar, uygulama kimlikleri, Şema 1 güncelleme sözleşmesi ve Ed25519 güven zinciri %100 korunur.
