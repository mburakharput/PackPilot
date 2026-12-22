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

- **Çoklu Teknoloji Derleme & Paketleme:** Python, PySide6, Electron, Rust/Tauri ve diğer Windows projelerini tek merkezden derleme ve paketleme.
- **Kontrollü Regresyon & Doğrulama:** Kapsamlı otomatik test paketi (600+ test), SHA-256 dosya bütünlüğü doğrulaması ve kanıt raporlaması.
- **Windows Sandbox İzolasyonu:** Kurulum ve yükseltme senaryolarını ana sisteme dokunmadan izole Windows Sandbox ortamında test etme (`SANDBOX_BUILD.md`).
- **Yayın Güvenliği:** İmza/manifest kontrolleri, yayın onayı kapıları ve geri alma güvenliği ([GUVENLIK.md](GUVENLIK.md)).

---

## Kurulum & Çalıştırma

> **Gereksinimler:** Windows 11, Python 3.12+

```powershell
git clone https://github.com/mburakharput/PackPilot.git
cd PackPilot
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv\Scripts\python.exe main.py
```

### Testleri Çalıştırma
```powershell
powershell -ExecutionPolicy Bypass -File .\Test-PackPilot.ps1
```

---

## Proje Yapısı

```text
PackPilot/
├── main.py                  # Ana uygulama giriş noktası
├── src/
│   ├── ui/                  # PySide6 paneller, diyaloglar, tema ve navigasyon (40 modül)
│   ├── runner/              # Yerel/uzak koşucu, kuyruk ve Windows deneme modülleri (30 modül)
│   ├── release/             # Yayın, taslak, teslimat, kurtarma ve güncelleyici (32 modül)
│   ├── github/              # GitHub eşitleme, PR kapısı ve Actions inceleme (9 modül)
│   ├── signing/             # İmzalama, makbuz, aday doğrulama ve ikili yama (24 modül)
│   └── packaging/           # Paketleme, derleme, kaynak inceleme ve profiller (37 modül)
├── packpilot_core/          # Çekirdek sözleşmeler, adaptörler ve servisler
├── tests/                   # Otomatik test paketi
├── assets/                  # Simge ve görsel kaynaklar
├── tools/                   # Derleme ve yardımcı CLI araçları
└── build-windows.ps1        # Windows derleme betiği
```

---

## Önemli Belgeler

- [GELISTIRME_DURUMU.md](GELISTIRME_DURUMU.md) — Güncel aşama ve kabul tablosu
- [GUVENLIK.md](GUVENLIK.md) — Yayın ve paketleme güvenlik ilkeleri
- [SANDBOX_BUILD.md](SANDBOX_BUILD.md) — Windows Sandbox derleme/test akışı
- [TEKNOLOJI.md](TEKNOLOJI.md) — Desteklenen proje teknolojileri
- [REGRESYON.md](REGRESYON.md) — Regresyon test kapsamı

---

## Lisans

Bu proje [MIT Lisansı](LICENSE) altında lisanslanmıştır.
