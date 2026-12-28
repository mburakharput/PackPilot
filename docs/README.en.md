<p align="center">
  <img src="../assets/packpilot-logo.png" alt="PackPilot Logo" width="96" height="96" />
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
  <a href="../README.md"><img src="https://img.shields.io/badge/Dil-Türkçe-E30A17?style=for-the-badge" alt="Türkçe" /></a>
  <a href="README.en.md"><img src="https://img.shields.io/badge/Language-English-2563EB?style=for-the-badge" alt="English" /></a>
</p>

---

## Key Features

- **Multi-Technology Build & Packaging:** Build and package 14 technology families / 8 Windows desktop families (`Python`, `JavaScript / TypeScript / Electron / Next.js`, `.NET / C#`, `Rust / Cargo / Tauri`, `C / C++`, `Java`, `Go / Wails`, `Flutter Windows`), composite/hybrid projects, and **Browser Extensions** (`Chrome / Edge / Firefox · MV2/MV3`) from a single application.
- **Technology Identity & Live Progress:** Inline SVG badges for technologies and sub-technologies, live stage status indicators (running / succeeded / failed), and a unified operation journal.
- **Controlled Regression Testing & Validation:** 784 test files across 7 suites (`unit`, `integration`, `ui`, `security`, `packaging`, `windows`, `sandbox` · 5,300+ tests), SHA-256 file integrity verification (`metadata/PACKAGE_FILES_SHA256.json`), and evidence reporting.
- **Windows Sandbox Isolation:** Test installation and upgrade scenarios in an isolated Windows Sandbox environment without modifying the host system.
- **Release Security:** Signature and manifest checks, release approval gates, and rollback safety.

---

## Installation & Launch

> **Requirements:** Windows 11, Python 3.12+

```powershell
git clone https://github.com/mburakharput/PackPilot.git
cd PackPilot
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

### Running Tests
```powershell
python -m pip install -r requirements.txt
.\tools\tests\Test-Windows.ps1
.\tools\tests\Test-Windows.ps1 -Quick
.\tools\tests\Test-Windows.ps1 -Resume
.\tools\tests\Test-Windows.ps1 -FailedOnly
python -m pytest tests
```

The default and `-Full` run all tests. `Testi-Baslat.bat` forwards the same arguments. Use `-Quick` for critical checks or select one category with `-Unit`, `-Integration`, `-UI`, `-Security`, `-Packaging`, `-Windows` or `-Sandbox`. Sandbox tests exercise host contracts without a live installation.

`-Resume` retries failures and unfinished cases in the saved suite. Source, configuration or dependency changes restart that suite. `-FailedOnly` selects recorded failures only. Logs and JUnit XML are in `test-sonuclari/`.

---

## Project Structure

```text
PackPilot/
├── main.py                      # Main application entry point
├── PackPilot.bat                # Windows quick launcher
├── requirements.txt             # Unified runtime, build, and test dependencies
├── Testi-Baslat.bat             # Quick launcher for Test-Windows.ps1
├── build-windows.ps1            # Windows build script
├── src/
│   ├── ui/                      # PySide6 panels, dialogs, themes, and navigation (41 modules)
│   ├── runner/                  # Local/remote runner, queue, and Windows trial modules (31 modules)
│   ├── release/                 # Release, draft, delivery, recovery, and updater (33 modules)
│   ├── github/                  # GitHub synchronization, PR gate, and Actions review (10 modules)
│   ├── signing/                 # Signing, receipts, candidate verification, and binary patching (25 modules)
│   └── packaging/               # Packaging, building, source review, and profiles (38 modules)
├── packpilot_core/              # Core contracts, adapters, and services (368 modules)
├── tests/                       # Automated test suite (784 test files, 7 categories)
├── assets/                      # Icon and image assets
├── docs/                        # English README and technology support matrix
├── metadata/                    # PACKAGE_INFO.json and SHA-256 index
└── tools/                       # Build, test (tools/tests/), and CLI tools
```

---

## Related Files

- [TEKNOLOJI.md](TEKNOLOJI.md) — Detailed technology support matrix (Turkish)
- [requirements.txt](../requirements.txt) — Runtime, build, and test dependencies
- [PackPilot.bat](../PackPilot.bat) — Windows launcher script
- [tools/tests/Test-Windows.ps1](../tools/tests/Test-Windows.ps1) — Categorized test runner (`Testi-Baslat.bat`)
- [metadata/PACKAGE_FILES_SHA256.json](../metadata/PACKAGE_FILES_SHA256.json) — SHA-256 file integrity index
- [packpilot-tests.json](../packpilot-tests.json) — Test suites and configuration
- [LICENSE](../LICENSE) — MIT license text

---

## License

This project is licensed under the [MIT License](../LICENSE).
