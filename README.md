<p align="center">
  <img src="assets/packpilot-logo.png" alt="PackPilot Logo" width="96" height="96" />
</p>

<h1 align="center">PackPilot</h1>

<p align="center">
  <strong>Farklı yazılım teknolojileri için Windows derleme, otomatik regresyon testi, sandbox doğrulama, paketleme ve kontrollü yayın yönetim merkezi.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12" />
  <img src="https://img.shields.io/badge/PySide6-Qt6-41CD52?logo=qt&logoColor=white" alt="PySide6" />
  <img src="https://img.shields.io/badge/Platform-Windows%2011-0078D6?logo=windows&logoColor=white" alt="Windows 11" />
  <img src="https://img.shields.io/badge/License-MIT-indigo" alt="MIT License" />
</p>

<p align="center">
  <a href="README.md"><img src="https://img.shields.io/badge/Dil-Türkçe-E30A17?style=for-the-badge" alt="Türkçe" /></a>
  <a href="README.en.md"><img src="https://img.shields.io/badge/Language-English-2563EB?style=for-the-badge" alt="English" /></a>
</p>

---

## Öne Çıkan Özellikler

- **Çoklu Teknoloji Derleme & Paketleme:** 14 teknoloji ailesi / 8 Windows masaüstü ailesi (`Python`, `JavaScript / TypeScript / Electron / Next.js`, `.NET / C#`, `Rust / Cargo / Tauri`, `C / C++`, `Java`, `Go / Wails`, `Flutter Windows`), karma/hibrit projeler ve **Tarayıcı Eklentileri** (`Chrome / Edge / Firefox · MV2/MV3`) için tek merkezden derleme ve paketleme.
- **Teknoloji Kimliği & Canlı İşlem Takibi:** Her teknoloji ve alt teknoloji için satır içi SVG rozetler, canlı aşama durum göstergeleri (devam eden / başarılı / başarısız) ve birleşik işlem günlüğü.
- **Kontrollü Regresyon & Doğrulama:** 7 kategoride 784 test dosyası (`unit`, `integration`, `ui`, `security`, `packaging`, `windows`, `sandbox` · 5.300+ test), SHA-256 dosya bütünlüğü doğrulaması (`PACKAGE_FILES_SHA256.json`) ve kanıt raporlaması.
- **Windows Sandbox İzolasyonu:** Kurulum ve yükseltme senaryolarını ana sisteme dokunmadan izole Windows Sandbox ortamında test etme.
- **Yayın Güvenliği:** İmza/manifest kontrolleri, yayın onayı kapıları ve geri alma güvenliği.

---

## Kurulum & Çalıştırma

> **Gereksinimler:** Windows 11, Python 3.12+

```powershell
git clone https://github.com/mburakharput/PackPilot.git
cd PackPilot
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

### Testleri Çalıştırma
```powershell
python -m pip install -r requirements.txt
.\Test-Windows.ps1
.\Test-Windows.ps1 -Quick
.\Test-Windows.ps1 -Resume
.\Test-Windows.ps1 -FailedOnly
python -m pytest tests
```

Varsayılan komut ve `-Full` tüm testleri çalıştırır. `Testi-Baslat.bat` aynı seçenekleri iletir. Kritik kontroller için `-Quick`, tek kategori için `-Unit`, `-Integration`, `-UI`, `-Security`, `-Packaging`, `-Windows` veya `-Sandbox` kullanın. Sandbox testleri gerçek kurulum yapmadan ana sistem sözleşmelerini denetler.

`-Resume` kayıtlı grupta başarısız ve yarım kalan testlerden devam eder. Kaynak, yapılandırma veya bağımlılık değişirse grubu baştan çalıştırır. `-FailedOnly` yalnızca kayıtlı hataları çalıştırır. Günlükler ve JUnit XML dosyaları `test-sonuclari/` altındadır.

---

## Proje Yapısı

```text
PackPilot/
├── main.py                      # Ana uygulama giriş noktası
├── PackPilot.bat                # Windows hızlı başlatıcı
├── requirements.txt             # Birleşik çalışma, derleme ve test bağımlılıkları
├── Test-Windows.ps1             # Kategorili Windows test çalıştırıcısı
├── Testi-Baslat.bat             # Test-Windows.ps1 için hızlı başlatıcı
├── build-windows.ps1            # Windows derleme betiği
├── PACKAGE_FILES_SHA256.json    # Dosya bütünlüğü SHA-256 dizini
├── src/
│   ├── ui/                      # PySide6 paneller, diyaloglar, tema ve navigasyon (41 modül)
│   ├── runner/                  # Yerel/uzak koşucu, kuyruk ve Windows deneme modülleri (31 modül)
│   ├── release/                 # Yayın, taslak, teslimat, kurtarma ve güncelleyici (33 modül)
│   ├── github/                  # GitHub eşitleme, PR kapısı ve Actions inceleme (10 modül)
│   ├── signing/                 # İmzalama, makbuz, aday doğrulama ve ikili yama (25 modül)
│   └── packaging/               # Paketleme, derleme, kaynak inceleme ve profiller (38 modül)
├── packpilot_core/              # Çekirdek sözleşmeler, adaptörler ve servisler (368 modül)
├── tests/                       # Otomatik test paketi (784 test dosyası, 7 kategori)
├── assets/                      # Simge ve görsel kaynaklar
└── tools/                       # Derleme ve yardımcı CLI araçları
```

---

## İlgili Dosyalar

- [TEKNOLOJI.md](TEKNOLOJI.md) — Detaylı teknoloji destek matrisi
- [requirements.txt](requirements.txt) — Çalışma, derleme ve test bağımlılıkları
- [PackPilot.bat](PackPilot.bat) — Windows başlatma betiği
- [Test-Windows.ps1](Test-Windows.ps1) — Kategorili test çalıştırıcısı (`Testi-Baslat.bat`)
- [PACKAGE_FILES_SHA256.json](PACKAGE_FILES_SHA256.json) — SHA-256 dosya bütünlüğü dizini
- [packpilot-tests.json](packpilot-tests.json) — Test grupları ve yapılandırma
- [LICENSE](LICENSE) — MIT lisans metni

---

## Lisans

Bu proje [MIT Lisansı](LICENSE) altında lisanslanmıştır.
