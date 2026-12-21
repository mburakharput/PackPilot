"""Explicitly approved single-tool installation via Windows Package Manager.

Never installs as part of checking, syncing, building, or opening the UI.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import os
import shutil
import subprocess
import sys

# Curated winget IDs; npm ships with Node.js and is intentionally not independent.
PACKAGES = {
    'git': ('Git', 'Git.Git'),
    'gh': ('GitHub CLI', 'GitHub.cli'),
    'python': ('Python 3.13', 'Python.Python.3.13'),
    'node': ('Node.js LTS', 'OpenJS.NodeJS.LTS'),
    'dotnet': ('.NET SDK 10 LTS', 'Microsoft.DotNet.SDK.10'),
    'iscc': ('Inno Setup 6', 'JRSoftware.InnoSetup'),
    'rustup': ('Rustup', 'Rustlang.Rustup'),
    'go': ('Go', 'GoLang.Go'),
    'cmake': ('CMake', 'Kitware.CMake'),
    'ninja': ('Ninja', 'Ninja-build.Ninja'),
    'meson': ('Meson', 'mesonbuild.meson'),
    'gradle': ('Gradle', 'Gradle.Gradle'),
    'java': ('Eclipse Temurin JDK 21', 'EclipseAdoptium.Temurin.21.JDK'),
    'makensis': ('NSIS', 'NSIS.NSIS'),
    'wix': ('WiX Toolset 3 (candle/light)', 'WiXToolset.WiXToolset'),
}

_INSTALL_PROBE_TOOL = {
    'git': 'git', 'gh': 'gh', 'python': 'python', 'node': 'node', 'dotnet': 'dotnet', 'iscc': 'iscc',
    'rustup': 'rustup', 'go': 'go', 'cmake': 'cmake', 'ninja': 'ninja',
    'meson': 'meson', 'gradle': 'gradle', 'java': 'javac',
    'makensis': 'makensis', 'wix': 'wix',
}


def install_command(tool, *, platform=None, which=shutil.which):
    if tool not in PACKAGES:
        raise ValueError('Desteklenmeyen kurulum aracı: ' + tool)
    platform = sys.platform if platform is None else platform
    if platform != 'win32':
        raise RuntimeError('Araç kurulumu yalnızca Windows üzerinde desteklenir.')
    winget = which('winget.exe') or which('winget')
    if not winget:
        raise RuntimeError('winget bulunamadı. Microsoft App Installer gerekli.')
    return [winget, 'install', '--id', PACKAGES[tool][1], '--exact',
            '--source', 'winget', '--accept-source-agreements',
            '--accept-package-agreements', '--disable-interactivity']


def install(tool, *, approved=False):
    if approved is not True:
        raise RuntimeError('Kurulum için kullanıcı onayı gerekli; Mühendislik Merkezi onayını veya --approved seçeneğini kullanın.')
    cmd = install_command(tool)
    print(f'Onaylanan araç kuruluyor: {PACKAGES[tool][0]} ({PACKAGES[tool][1]})', flush=True)
    print('Kaynak: winget; paket kimliği tam eşleşmeli. WinGet manifestindeki InstallerSha256 değeri indirme sırasında doğrulanır.', flush=True)
    result = subprocess.call(cmd)
    if result != 0:
        return result
    # Do not equate a successful package-manager exit with a usable SDK. Verify
    # the executable/version if this process can already see the refreshed PATH.
    try:
        from packpilot_core.services.toolchain_center import probe_tool
        probe = probe_tool(_INSTALL_PROBE_TOOL[tool], run_health_check=True)
        if probe.installed and probe.healthy and probe.version:
            print(f'KURULUM_DOGRULANDI={tool} v{probe.version} ({probe.path})', flush=True)
        else:
            print('KURULUM_BEKLIYOR=WinGet işlemi başarılı; ancak mevcut oturumda SDK yolu/sürümü henüz doğrulanamadı. '
                  'Yeni terminal veya PackPilot oturumu açıp SDK Sağlık Taramasını tekrarlayın.', flush=True)
    except Exception as exc:
        print('KURULUM_BEKLIYOR=WinGet işlemi başarılı; sağlık doğrulaması tamamlanamadı: ' + str(exc), flush=True)
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--tool', choices=sorted(PACKAGES), required=True)
    parser.add_argument('--approved', action='store_true',
                        help='Kullanıcı tarafından açıkça onaylanan tek araç kurulumunu başlat')
    args = parser.parse_args()
    try:
        sys.exit(install(args.tool, approved=args.approved))
    except RuntimeError as exc:
        parser.error(str(exc))
