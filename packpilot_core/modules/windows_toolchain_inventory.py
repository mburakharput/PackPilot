"""Read-only MSVC / Windows SDK file inventory, not a working toolchain test.

Default locations and explicit environment hints only. No vcvars scripts,
registry edits, downloads or compiler invocations are performed.
"""
from pathlib import Path
import os
import re
from path_safety import reject_reparse_path

_ARCH = {'x86': 'x86', 'x64': 'x64', 'arm64': 'arm64'}
_VERSION = re.compile(r'\d+(?:\.\d+){1,3}\Z')


def _valid(path, *, directory=False):
    try:
        checked = reject_reparse_path(Path(path).absolute())
        return checked.is_dir() if directory else checked.is_file()
    except (OSError, ValueError):
        return False


def _versions(root):
    if not _valid(root, directory=True):
        return []
    try:
        return sorted((p for p in root.iterdir() if _VERSION.fullmatch(p.name)
                       and _valid(p, directory=True)),
                      key=lambda p: tuple(map(int, p.name.split('.'))), reverse=True)
    except OSError:
        return []


def inspect_windows_toolchain(architecture='x64', *, env=None):
    if architecture not in _ARCH:
        raise ValueError('Hedef mimari x86, x64 veya arm64 olmalıdır')
    env = os.environ if env is None else env
    bases = [Path(env[key]) for key in ('ProgramFiles(x86)', 'ProgramFiles')
             if env.get(key) and Path(env[key]).is_absolute()]
    vc_roots = set()
    sdk_roots = {base / 'Windows Kits' / '10' for base in bases}
    for base in bases:
        for year in ('2022', '2019'):
            for edition in ('BuildTools', 'Community', 'Professional', 'Enterprise'):
                vc_roots.add(base / 'Microsoft Visual Studio' / year / edition / 'VC' / 'Tools' / 'MSVC')
    if env.get('VSINSTALLDIR') and Path(env['VSINSTALLDIR']).is_absolute():
        vc_roots.add(Path(env['VSINSTALLDIR']) / 'VC' / 'Tools' / 'MSVC')
    if env.get('WindowsSdkDir') and Path(env['WindowsSdkDir']).is_absolute():
        sdk_roots.add(Path(env['WindowsSdkDir']))
    compilers, sdks = [], []
    for root in sorted(vc_roots):
        for version in _versions(root):
            for host in ('Hostx64', 'Hostx86', 'Hostarm64'):
                binary = version / 'bin' / host / architecture
                required = [binary / 'cl.exe', binary / 'link.exe', version / 'include' / 'vector',
                            version / 'lib' / architecture / 'libcmt.lib']
                if all(_valid(p) for p in required):
                    compilers.append({'version': version.name, 'host': host, 'path': str(binary)})
    for root in sorted(sdk_roots):
        for version in _versions(root / 'Include'):
            lib = root / 'Lib' / version.name
            required = [version / 'um' / 'Windows.h', version / 'ucrt' / 'stdio.h',
                        version / 'shared' / 'sdkddkver.h', lib / 'um' / architecture / 'kernel32.lib',
                        lib / 'ucrt' / architecture / 'ucrt.lib']
            if all(_valid(p) for p in required):
                sdks.append({'version': version.name, 'path': str(root)})
    return {'schema': 1, 'architecture': architecture, 'msvc_candidates': compilers,
            'sdk_candidates': sdks, 'file_inventory_complete': bool(compilers and sdks),
            'compile_verified': False, 'execution_authorized': False}
