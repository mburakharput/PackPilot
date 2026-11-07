"""Explicitly approved single-tool installation via Windows Package Manager.

Never installs as part of checking, syncing, building, or opening the UI.
"""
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
    'iscc': ('Inno Setup 6', 'JRSoftware.InnoSetup'),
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


def install(tool):
    cmd = install_command(tool)
    print(f'Onaylanan araç kuruluyor: {PACKAGES[tool][0]} ({PACKAGES[tool][1]})', flush=True)
    return subprocess.call(cmd)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--tool', choices=sorted(PACKAGES), required=True)
    args = parser.parse_args()
    sys.exit(install(args.tool))
