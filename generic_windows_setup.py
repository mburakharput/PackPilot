"""Shared metadata and installer steps for generic Windows outputs."""
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import zipfile

from build_receipt import verify_windows_pe
from common_setup_template import write_setup
from tool_check import check_tools

VERSION = re.compile(r'\d+\.\d+(?:\.\d+){0,2}\Z')
FALLBACK_ICON = Path(__file__).parent / 'assets' / 'package-pilotage.ico'


def resolve_version(source, explicit):
    candidates = [explicit] if explicit else []
    for filename in ('PACKAGE_INFO.json', 'package.json'):
        path = source / filename
        if path.is_file():
            try:
                candidates.append(json.loads(path.read_text(encoding='utf-8-sig')).get('version'))
            except (OSError, ValueError, AttributeError):
                pass
    if (source / 'VERSION.txt').is_file():
        candidates.append((source / 'VERSION.txt').read_text(encoding='utf-8-sig').strip())
    for version in candidates[:1] if explicit else candidates:
        if isinstance(version, str) and VERSION.fullmatch(version) and all(int(x) <= 65535 for x in version.split('.')):
            return version
    if explicit:
        raise ValueError('Sürümü 1.0.0 biçiminde girin.')
    return '1.0.0'


def choose_icon(source, explicit):
    if explicit:
        path = Path(explicit).expanduser()
        if path.suffix.lower() != '.ico' or path.is_symlink() or not path.is_file():
            raise ValueError('Geçerli bir Windows .ico simgesi seçin.')
        return path.absolute()
    for relative in ('app.ico', 'icon.ico', 'assets/app.ico', 'assets/icon.ico',
                     'assets/package-pilotage.ico'):
        path = source / relative
        if path.is_file():
            return path
    return FALLBACK_ICON


def write_version_info(path, name, version, publisher):
    parts = tuple(int(x) for x in version.split('.'))
    parts += (0,) * (4 - len(parts))
    values = {'CompanyName': publisher, 'FileDescription': name, 'FileVersion': version,
              'OriginalFilename': name + '.exe', 'ProductName': name, 'ProductVersion': version}
    entries = ', '.join(f'StringStruct({key!r}, {value!r})' for key, value in values.items())
    path.write_text(
        f"VSVersionInfo(ffi=FixedFileInfo(filevers={parts!r}, prodvers={parts!r}, "
        "mask=63, flags=0, OS=4, fileType=1, subtype=0, date=(0, 0)), "
        f"kids=[StringFileInfo([StringTable('040904B0', [{entries}])]), "
        "VarFileInfo([VarStruct('Translation', [1033, 1200])])])",
        encoding='utf-8')
    return path


def installer_compiler(mode):
    if mode == 'portable':
        return None
    compiler = check_tools()['iscc']['path']
    if not compiler and mode == 'setup':
        raise ValueError('Windows kurulum dosyası için Inno Setup gerekli. Gerekli Araçlar bölümünden kurun veya Taşınabilir paket seçin.')
    return compiler


def create_installer(work, executable, payload, name, version, publisher, icon, compiler):
    verify_windows_pe(executable)
    with executable.open('rb') as stream:
        stream.seek(0x3c)
        offset = int.from_bytes(stream.read(4), 'little')
        stream.seek(offset + 4)
        machine = struct.unpack('<H', stream.read(2))[0]
    if machine != 0x8664:
        raise ValueError('Ortak kurulum şablonu şu anda x64 Windows EXE destekliyor.')
    bundle = work / 'installer'
    bundle.mkdir()
    dist = bundle / 'dist'
    if payload:
        from local_source_prepare import copy_project
        copy_project(payload, dist)
    else:
        dist.mkdir()
        shutil.copy2(executable, dist / executable.name)
    shutil.copy2(icon, bundle / 'app.ico')
    script = write_setup(bundle / 'setup.iss', name, version, executable.name,
                         publisher=publisher, include_tree=bool(payload), per_user=True)
    output = bundle / 'output'
    output.mkdir()
    print('Windows kurulum dosyası hazırlanıyor.', flush=True)
    subprocess.run([compiler, '/Qp', '/O' + str(output), '/F' + name + '-Setup', str(script)],
                   cwd=bundle, check=True)
    result = output / (name + '-Setup.exe')
    verify_windows_pe(result)
    return result
