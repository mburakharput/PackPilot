"""Build and verify the local Package Pilotage source ZIP."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile
import zipfile

from common_release_layout import VERSION

TEST_FILES = ('tests/test_pilotage_identity.py', 'tests/test_automatic_mode_ui.py',
              'tests/test_local_delivery.py')
MANIFEST = 'PACKAGE_FILES_SHA256.json'
REQUIRED = {'main.py', 'VERSION.txt', 'PACKAGE_INFO.json', 'requirements.txt',
            'Package-Pilotage.bat', 'assets/package-pilotage-logo.png'}


def archive_name(version):
    if not VERSION.fullmatch(version):
        raise ValueError('Geçersiz sürüm')
    return f'Package-Pilotage-{version}-Yerel.zip'


def check_identity(version_text, metadata, version):
    archive_name(version)
    if (version_text.strip() != version or metadata.get('version') != version
            or metadata.get('name') != 'Package Pilotage'):
        raise ValueError('Package Pilotage kimliği veya sürümü uyuşmuyor')


def verify_archive(path, version):
    if Path(path).name != archive_name(version):
        raise ValueError('Paket dosya adı uyuşmuyor')
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if (len(names) != len({name.casefold() for name in names})
                or any(name.startswith('/') or '\\' in name or ':' in name
                       or any(part in ('', '.', '..') for part in name.split('/'))
                       for name in names)):
            raise ValueError('Güvenli olmayan ZIP dosya yolu')
        if not REQUIRED.union({MANIFEST}).issubset(names):
            raise ValueError('Paketin gerekli dosyaları eksik')
        check_identity(archive.read('VERSION.txt').decode('utf-8'),
                       json.loads(archive.read('PACKAGE_INFO.json')), version)
        expected = json.loads(archive.read(MANIFEST))
        actual = {name: hashlib.sha256(archive.read(name)).hexdigest()
                  for name in names if name != MANIFEST}
        if expected != actual:
            raise ValueError('ZIP dosyalarınin SHA-256 değerleri uyuşmuyor')


def package(source, output, version):
    from local_source_prepare import _file_manifest
    files, _ = _file_manifest(source)
    selected = {}
    for name, info in files.items():
        relative = PurePosixPath(name)
        if (len(relative.parts) == 1 and relative.suffix in {'.py', '.bat', '.ps1', '.md'}
                or name in REQUIRED
                or relative.parts[0] in {'assets', 'tests', 'tools'}
                or relative.parts[0] == 'docs' and relative.suffix == '.md'):
            selected[name] = info['sha256']
    if not REQUIRED.issubset(selected):
        raise ValueError('Gerekli paket dosyaları eksik')
    target = output / archive_name(version)
    with tempfile.TemporaryDirectory(dir=output) as temporary:
        staging = Path(temporary) / target.name
        with zipfile.ZipFile(staging, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
            for name in sorted(selected):
                archive.write(source / name, name)
            archive.writestr(MANIFEST, json.dumps(selected, indent=2, sort_keys=True))
        verify_archive(staging, version)
        # Windows rename is atomic and fails if the destination exists.
        if os.name == 'nt':
            staging.rename(target)
        else:
            os.link(staging, target)
    print(f'ZIP doğrulandı: {len(selected)} dosya, SHA-256 kayıtları eşleşti.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('version')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--test', action='store_true')
    args = parser.parse_args()
    source = args.source.resolve()
    check_identity((source / 'VERSION.txt').read_text(encoding='utf-8'),
                   json.loads((source / 'PACKAGE_INFO.json').read_bytes()), args.version)
    if args.test:
        env = {**os.environ, 'QT_QPA_PLATFORM': 'offscreen', 'PYTEST_DISABLE_PLUGIN_AUTOLOAD': '1'}
        with tempfile.TemporaryDirectory(dir=source.parent) as temporary:
            return subprocess.run([sys.executable, str(source / 'tools/run_audit_tests.py'),
                                   '-q', *TEST_FILES, '--basetemp', str(Path(temporary) / 'pytest')],
                                  cwd=source, env=env, check=False).returncode
    for path in source.glob('*.py'):
        compile(path.read_bytes(), str(path), 'exec')
    print('Python dosyaları ve sürüm bilgileri doğrulandı.')
    if args.output:
        package(source, args.output, args.version)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
