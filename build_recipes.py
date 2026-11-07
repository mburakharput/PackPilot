"""Reviewed per-project build entry points; inspection only, never execute here."""
from pathlib import Path

# These entry points were checked against the private GitHub repositories.
# Existence does not mean that a Windows build, signature, or installer is verified.
RECIPES = {
    'package-pilotage': ('main.py', 'Package-Pilotage.bat', 'requirements.txt'),
    'rundows': ('Windows_Kurulum_Olustur.ps1',),
    'izrota': ('manifest.json', 'popup.html'),
    'paranoya': ('requirements-build.txt',),
    'mediasist': ('packaging/build_windows.py', 'release-config.json'),
    'ogretmen-asistani': ('package.json', 'package-lock.json',
                          'desktop/build-windows.ps1', 'desktop/setup.iss',
                          '.github/workflows/windows-candidate.yml'),
    'video-rip-studio': ('YAYIN_HAZIRLIK.md',),
    'playlist-studio': ('packaging/build_windows.py', 'release-config.json'),
    'kanalizasyon': ('packaging/build_windows.py', 'release-config.json'),
    'mizansen': ('packaging/build_windows.py', 'release-config.json'),
    'e-okul-yardimcisi': ('manifest.json',),
}

KINDS = {
    'package-pilotage': 'Python / PySide6 kaynak paketi',
    'rundows': 'Windows / Python-PySide6',
    'izrota': 'Chrome/Edge / Manifest V3',
    'paranoya': 'Windows / Python',
    'mediasist': 'Windows / Python',
    'ogretmen-asistani': 'Next.js / özel Windows Setup (yükseltme ve yayın profili doğrulanmadı)',
    'video-rip-studio': 'Windows / paket arşivi ve PowerShell',
    'playlist-studio': 'Windows / Python-Tkinter',
    'kanalizasyon': 'Windows / Python',
    'mizansen': 'Windows / Python',
    'e-okul-yardimcisi': 'Chrome/Edge / Manifest V3',
}

def inspect_recipe(source: Path, app: str) -> tuple[list[str], list[str]]:
    if app not in RECIPES:
        raise ValueError('Bilinmeyen proje')
    existing, missing = [], []
    for item in RECIPES[app]:
        file = source / item
        if file.is_file() and file.resolve().is_relative_to(source.resolve()):
            existing.append(item)
        else:
            missing.append(item)
    return existing, missing
