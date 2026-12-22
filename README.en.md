<p align="center">
  <img src="assets/packpilot-logo.png" alt="PackPilot Logo" width="96" height="96" />
</p>

<h1 align="center">PackPilot</h1>

<p align="center">
  <strong>A centralized Windows build, automated regression testing, sandbox validation, packaging, and controlled release management application for multiple software technologies.</strong>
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

## Key Features

- **Multi-Technology Build & Packaging:** Build and package Python, PySide6, Electron, Rust/Tauri, and other Windows projects from a single application.
- **Controlled Regression Testing & Validation:** Comprehensive automated test suite (600+ tests), SHA-256 file integrity verification, and evidence reporting.
- **Windows Sandbox Isolation:** Test installation and upgrade scenarios in an isolated Windows Sandbox environment without modifying the host system (`SANDBOX_BUILD.md`).
- **Release Security:** Signature and manifest checks, release approval gates, and rollback safety ([GUVENLIK.md](GUVENLIK.md)).

---

## Installation & Launch

> **Requirements:** Windows 11, Python 3.12+

```powershell
git clone https://github.com/mburakharput/PackPilot.git
cd PackPilot
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.\.venv\Scripts\python.exe main.py
```

### Running Tests
```powershell
powershell -ExecutionPolicy Bypass -File .\Test-PackPilot.ps1
```

---

## Project Structure

```text
PackPilot/
├── main.py                  # Main application entry point
├── src/
│   ├── ui/                  # PySide6 panels, dialogs, themes, and navigation (40 modules)
│   ├── runner/              # Local/remote runner, queue, and Windows trial modules (30 modules)
│   ├── release/             # Release, draft, delivery, recovery, and updater (32 modules)
│   ├── github/              # GitHub synchronization, PR gate, and Actions review (9 modules)
│   ├── signing/             # Signing, receipts, candidate verification, and binary patching (24 modules)
│   └── packaging/           # Packaging, building, source review, and profiles (37 modules)
├── packpilot_core/          # Core contracts, adapters, and services
├── tests/                   # Automated test suite
├── assets/                  # Icon and image assets
├── tools/                   # Build and auxiliary CLI tools
└── build-windows.ps1        # Windows build script
```

---

## Important Documents

- [GELISTIRME_DURUMU.md](GELISTIRME_DURUMU.md) — Current stage and acceptance table
- [GUVENLIK.md](GUVENLIK.md) — Release and packaging security principles
- [SANDBOX_BUILD.md](SANDBOX_BUILD.md) — Windows Sandbox build/test workflow
- [TEKNOLOJI.md](TEKNOLOJI.md) — Supported project technologies
- [REGRESYON.md](REGRESYON.md) — Regression test coverage

---

## License

This project is licensed under the [MIT License](LICENSE).
