"""Read-only dependency discovery for Paketleme Merkezi.
No downloads, installs, or shell command execution are performed.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def _inno_candidates(env):
    profile = env.get('USERPROFILE')
    if profile:
        for version in ('6', '7'):
            yield Path(profile) / 'AppData' / 'Local' / 'Programs' / f'Inno Setup {version}' / 'ISCC.exe'
    for key in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA'):
        base = env.get(key)
        if base:
            for suffix in ('Inno Setup 6/ISCC.exe', 'Inno Setup 7/ISCC.exe',
                           'Programs/Inno Setup 6/ISCC.exe'):
                yield Path(base) / suffix


def check_tools(which=shutil.which, env=None, is_file=None):
    """Return tool statuses without running the executables."""
    env = os.environ if env is None else env
    is_file = (lambda path: path.is_file()) if is_file is None else is_file
    entries = (
        ('git', 'Git', ('git',)),
        ('gh', 'GitHub CLI', ('gh',)),
        ('python', 'Python', ('py', 'python', 'python3')),
        ('node', 'Node.js', ('node',)),
        ('npm', 'npm', ('npm.cmd', 'npm')),
        ('dotnet', '.NET CLI', ('dotnet',)),
        ('cmake', 'CMake', ('cmake',)),
        ('cxx', 'C++ derleyicisi', ('cl.exe', 'g++', 'clang++', 'gcc')),
        ('java', 'Java derleyicisi', ('javac',)),
        ('jar', 'Java arşivleyici', ('jar',)),
        ('jpackage', 'Java Windows paketleyici', ('jpackage',)),
        ('maven', 'Maven', ('mvn.cmd', 'mvn')),
        ('gradle', 'Gradle', ('gradle.bat', 'gradle')),
        ('pyinstaller', 'PyInstaller', ('pyinstaller',)),
        ('iscc', 'Inno Setup', ('ISCC.exe', 'iscc')),
    )
    result = {}
    for key, title, executable_names in entries:
        path = next((str(p) for name in executable_names if (p := which(name))), None)
        if key == 'iscc' and path is None:
            path = next((str(p) for p in _inno_candidates(env) if is_file(p)), None)
        if key in {'cmake', 'cxx'} and path is None:
            candidates = []
            for variable in ('ProgramFiles(x86)', 'ProgramFiles'):
                if not env.get(variable):
                    continue
                for edition in ('BuildTools', 'Community', 'Professional', 'Enterprise'):
                    installation = Path(env[variable]) / 'Microsoft Visual Studio' / '2022' / edition
                    if key == 'cmake':
                        candidates.append(installation / 'Common7/IDE/CommonExtensions/Microsoft/CMake/CMake/bin/cmake.exe')
                    else:
                        compiler_root = installation / 'VC/Tools/MSVC'
                        if compiler_root.is_dir():
                            candidates.extend(sorted(compiler_root.glob('*/bin/Hostx64/x64/cl.exe'), reverse=True))
            path = next((str(p) for p in candidates if is_file(p)), None)
        result[key] = {'name': title, 'installed': bool(path), 'path': path}
    dotnet_path = result['dotnet']['path']
    sdk_versions = []
    if dotnet_path:
        sdk_root = Path(dotnet_path).resolve().parent / 'sdk'
        if sdk_root.is_dir():
            sdk_versions = sorted(
                path.name for path in sdk_root.iterdir()
                if path.is_dir() and re.fullmatch(r'\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?', path.name)
            )
    result['dotnet_sdk'] = {
        'name': '.NET SDK',
        'installed': bool(sdk_versions),
        'path': str(Path(dotnet_path).resolve().parent / 'sdk') if sdk_versions else None,
        'versions': sdk_versions,
    }
    return result


def format_report(result):
    lines = ['ARAÇ KONTROLÜ — salt okunur; kurulum başlatılmadı']
    for item in result.values():
        lines.append(f"{'[VAR]' if item['installed'] else '[EKSİK]'} {item['name']}" +
                     (f" — {item['path']}" if item['path'] else ''))
    lines.append('Not: Araçların kurulu görünmesi, sürüm ve derleme uyumluluğunu garanti etmez.')
    return '\n'.join(lines)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    status = check_tools()
    print(json.dumps(status, ensure_ascii=False, indent=2) if args.json else format_report(status))
