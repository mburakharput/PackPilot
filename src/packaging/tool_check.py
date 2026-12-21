"""Read-only dependency discovery for Paketleme Merkezi.
No downloads, installs, or shell command execution are performed.
"""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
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
        ('pnpm', 'pnpm', ('pnpm.cmd', 'pnpm')),
        ('yarn', 'Yarn', ('yarn.cmd', 'yarn')),
        ('bun', 'Bun', ('bun.exe', 'bun')),
        ('dotnet', '.NET CLI', ('dotnet',)),
        ('cargo', 'Rust Cargo', ('cargo',)),
        ('rustc', 'Rust derleyicisi', ('rustc',)),
        ('go', 'Go', ('go.exe', 'go')),
        ('rustup', 'Rustup', ('rustup',)),
        ('trunk', 'Trunk', ('trunk',)),
        ('dx', 'Dioxus CLI', ('dx',)),
        ('cargo_leptos', 'Leptos CLI', ('cargo-leptos',)),
        ('maturin', 'Maturin', ('maturin',)),
        ('cargo_tauri', 'Tauri CLI', ('cargo-tauri',)),
        ('cmake', 'CMake', ('cmake',)),
        ('meson', 'Meson', ('meson',)),
        ('ninja', 'Ninja', ('ninja',)),
        ('cxx', 'C++ derleyicisi', ('cl.exe', 'g++', 'clang++', 'gcc')),
        ('java', 'Java derleyicisi', ('javac',)),
        ('jar', 'Java arşivleyici', ('jar',)),
        ('jpackage', 'Java Windows paketleyici', ('jpackage',)),
        ('maven', 'Maven', ('mvn.cmd', 'mvn')),
        ('gradle', 'Gradle', ('gradle.bat', 'gradle')),
        ('flutter', 'Flutter', ('flutter.bat', 'flutter')),
        ('dart', 'Dart', ('dart.exe', 'dart')),
        ('pyinstaller', 'PyInstaller', ('pyinstaller',)),
        ('iscc', 'Inno Setup', ('ISCC.exe', 'iscc')),
        ('makensis', 'NSIS', ('makensis.exe', 'makensis')),
        ('wix', 'WiX Toolset', ('wix.exe', 'wix')),
        ('candle', 'WiX v3 Candle', ('candle.exe', 'candle')),
        ('light', 'WiX v3 Light', ('light.exe', 'light')),
        ('msbuild', 'MSBuild', ('MSBuild.exe', 'msbuild')),
        ('signtool', 'Windows SDK SignTool', ('signtool.exe', 'signtool')),
    )
    result = {}
    for key, title, executable_names in entries:
        path = next((str(p) for name in executable_names if (p := which(name))), None)
        if key == 'iscc' and path is None:
            path = next((str(p) for p in _inno_candidates(env) if is_file(p)), None)
        if key == 'makensis' and path is None:
            candidates = [Path(env[variable]) / 'NSIS' / 'makensis.exe'
                          for variable in ('ProgramFiles(x86)', 'ProgramFiles') if env.get(variable)]
            path = next((str(p) for p in candidates if is_file(p)), None)
        if key in {'candle', 'light'} and path is None:
            candidates = []
            for variable in ('ProgramFiles(x86)', 'ProgramFiles'):
                if not env.get(variable):
                    continue
                root = Path(env[variable])
                candidates.extend((root / f'WiX Toolset v{version}' / 'bin' / executable
                                   for version in ('3.14', '3.13', '3.12', '3.11')
                                   for executable in ((key + '.exe',))))
            path = next((str(p) for p in candidates if is_file(p)), None)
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
        # The executable came from an already validated tool lookup. Avoid
        # Windows final-path resolution here: inaccessible junction ancestors
        # can make GetFinalPathNameByHandle crash native callers on some hosts.
        sdk_root = Path(dotnet_path).absolute().parent / 'sdk'
        if sdk_root.is_dir():
            sdk_versions = sorted(
                path.name for path in sdk_root.iterdir()
                if path.is_dir() and re.fullmatch(r'\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.-]+)?', path.name)
            )
    if not result['wix']['installed'] and result['candle']['installed'] and result['light']['installed']:
        result['wix'].update(installed=True, path=result['candle']['path'],
                             detail='WiX v3 candle/light pair')
    result['dotnet_sdk'] = {
        'name': '.NET SDK',
        'installed': bool(sdk_versions),
        'path': str(Path(dotnet_path).absolute().parent / 'sdk') if sdk_versions else None,
        'versions': sdk_versions,
    }
    return result


def format_report(result):
    lines = ['ARAÇ KONTROLÜ — salt okunur; kurulum başlatılmadı']
    for item in result.values():
        lines.append(f"{'[VAR]' if item['installed'] else '[EKSİK]'} {item['name']}" +
                     (f" — {item['path']}" if item['path'] else '') +
                     (f" · sürüm {item['version']}" if item.get('version') else ''))
    lines.append('Not: Araçların kurulu görünmesi, sürüm ve derleme uyumluluğunu garanti etmez.')
    return '\n'.join(lines)


# Opt-in only. Do not execute project-supplied package scripts or tools when
# merely selecting a source. Only known arguments are permitted.
_VERSION_ARGS = {'git': ['--version'], 'gh': ['--version'], 'python': ['--version'],
                 'node': ['--version'], 'npm': ['--version'], 'pnpm': ['--version'],
                 'yarn': ['--version'], 'bun': ['--version'], 'dotnet': ['--version'],
                 'cargo': ['--version'], 'rustc': ['-vV'], 'rustup': ['--version'],
                 'cmake': ['--version'], 'meson': ['--version'], 'ninja': ['--version'],
                 'java': ['-version'], 'jpackage': ['--version'], 'trunk': ['--version'],
                 'dx': ['--version'], 'maturin': ['--version'], 'cargo_tauri': ['--version'],
                 'maven': ['--version'], 'gradle': ['--version'], 'flutter': ['--version'],
                 'dart': ['--version'], 'iscc': ['/?'], 'makensis': ['-VERSION'],
                 'wix': ['--version'], 'candle': ['-?'], 'light': ['-?'],
                 'msbuild': ['-version'], 'signtool': ['/?']}


def probe_versions(status, *, run=subprocess.run):
    """Explicit version probe of installed tools, outside the project directory.

    Output is an observation only; a version number never proves compatibility.
    Batch wrappers use the fixed-argument COMSPEC helper; project scripts are never probed.
    """
    import tempfile
    result = {name: dict(row) for name, row in status.items()}
    with tempfile.TemporaryDirectory(prefix='packpilot-tools-') as cwd:
        for name, args in _VERSION_ARGS.items():
            row = result.get(name)
            if not row or not row.get('installed'):
                continue
            path = Path(row['path']).absolute()
            if path.suffix.lower() == '.ps1' or not path.is_file():
                row['version_probe'] = 'not-probed'
                continue
            try:
                if path.suffix.lower() in ('.bat', '.cmd'):
                    from packpilot_core.services.toolchain_center import run_tool_command
                    proc = run_tool_command(str(path), args, cwd=cwd, timeout=10)
                else:
                    proc = run([str(path), *args], cwd=cwd, capture_output=True,
                               text=True, encoding='utf-8', errors='replace', timeout=10,
                               stdin=subprocess.DEVNULL, shell=False,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
                raw = (proc.stdout or '') + '\n' + (proc.stderr or '')
                version = re.search(r'(?<![0-9])\d+\.\d+(?:\.\d+)?(?:[-+][A-Za-z0-9.]+)?', raw)
                row['version_probe'] = 'observed' if proc.returncode == 0 and version else 'unknown'
                if row['version_probe'] == 'observed':
                    row['version'] = version.group(0)
                    if name == 'rustc':
                        target = re.search(r'^host:\s*([A-Za-z0-9_-]+)\s*$', raw, re.M)
                        if target:
                            row['host_target'] = target.group(1)
            except (OSError, subprocess.SubprocessError):
                row['version_probe'] = 'failed'
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--versions', action='store_true', help='Kurulu araçların sürümünü açıkça sorgula')
    parser.add_argument('--windows-toolchain', choices=('x86', 'x64', 'arm64'),
                        help='MSVC ve Windows SDK dosya envanteri (derleme testi değildir)')
    args = parser.parse_args()
    status = check_tools()
    if args.versions:
        status = probe_versions(status)
    if args.windows_toolchain:
        from windows_toolchain_inventory import inspect_windows_toolchain
        inventory = inspect_windows_toolchain(args.windows_toolchain)
        if args.json:
            print(json.dumps({'tools': status, 'windows_toolchain': inventory}, ensure_ascii=False, indent=2))
        else:
            print(format_report(status))
            print(json.dumps(inventory, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(status, ensure_ascii=False, indent=2) if args.json else format_report(status))
