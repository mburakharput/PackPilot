"""Build and verify the local PackPilot source ZIP."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_root = str(_pp_Path(__file__).resolve().parents[2])
if _pp_root not in _pp_sys.path:
    _pp_sys.path.insert(0, _pp_root)
from src._paths import ensure_paths
ensure_paths()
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

TEST_FILES = ('tests/test_approved_setup.py', 'tests/test_automatic_mode.py',
              'tests/test_dialog_language.py', 'tests/test_local_github_pr_automation.py',
              'tests/test_first_release_r86.py', 'tests/test_universal_release_r76.py',
              'tests/test_source_windows_recipe.py',
              'tests/test_r125_inno_customization_end_to_end.py', 'tests/test_r141_cross_technology_metadata.py',
              'tests/test_r144_expert_navigation_gate.py', 'tests/test_r147_expert_profile_confirmation.py',
              'tests/test_github_repository_preview.py', 'tests/test_expert_config_validation_r33.py',
              'tests/test_packpilot_package_identity_r95.py',
              'tests/test_self_desktop_contract_1322.py', 'tests/test_frozen_runtime_124.py')
MANIFEST = 'metadata/PACKAGE_FILES_SHA256.json'
# Canonical application identity, shared with PACKAGE_INFO.json and the app catalog.
PACKPILOT_IDENTITY = 'PackPilot'
REQUIRED = {'main.py', 'metadata/VERSION.txt', 'metadata/PACKAGE_INFO.json', 'requirements.txt',
            'PackPilot.bat', 'assets/packpilot-logo.png'}
SOURCE_BUILD_FILES = {'build-windows.ps1', 'windows-build.json', 'tools/build_packpilot_payload.py'}
HISTORICAL_TOOLS = {'audit_input_1319.py', 'finalize_snapshot_1319.py',
                    'finalize_snapshot_1320.py', 'finalize_snapshot_1321.py'}
OTHER_PROJECT_TOOLS = {'Playlist-Studio-Kurulum-Dogrulama.ps1', 'Playlist-Studio-Windows-Smoke.ps1',
                       'tests/test_playlist_smoke_script_regression.py'}


def archive_name(version):
    if not VERSION.fullmatch(version):
        raise ValueError('Geçersiz sürüm')
    return f'PackPilot-{version}-Yerel.zip'


def check_identity(version_text, metadata, version):
    archive_name(version)
    if (version_text.strip() != version or metadata.get('version') != version
            or metadata.get('name') != PACKPILOT_IDENTITY):
        raise ValueError('PackPilot kimliği veya sürümü uyuşmuyor')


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
        info_member = 'metadata/PACKAGE_INFO.json' if 'metadata/PACKAGE_INFO.json' in names else 'PACKAGE_INFO.json'
        ver_member = 'metadata/VERSION.txt' if 'metadata/VERSION.txt' in names else 'VERSION.txt'
        check_identity(archive.read(ver_member).decode('utf-8'),
                       json.loads(archive.read(info_member)), version)
        expected = json.loads(archive.read(MANIFEST))
        actual = {name: hashlib.sha256(archive.read(name)).hexdigest()
                  for name in names if name != MANIFEST}
        if expected != actual:
            raise ValueError('ZIP dosyalarınin SHA-256 değerleri uyuşmuyor')


def package(source, output, version):
    from local_source_prepare import _file_manifest
    files, _ = _file_manifest(source, excluded_root_directories=('test-sonuclari',))
    from signed_code_overlay import package_python_files
    package_files = {path.relative_to(source.absolute()).as_posix()
                     for path in package_python_files(source)}
    if not package_files.issubset(files):
        raise ValueError('Python paket kaynakları dosya envanterinde eksik')
    selected = {}
    for name, info in files.items():
        if name == MANIFEST:
            continue
        relative = PurePosixPath(name)
        # Old compiled helper is a generated artifact, not required source.
        if relative.parts[:2] == ('assets', 'updater'):
            continue
        if ((relative.suffix.lower() == '.md' and name != 'README.md')
                or name == 'Test-PackPilot-Build.ps1' or name in OTHER_PROJECT_TOOLS):
            continue
        if relative.parts[0] == 'tools' and relative.name in HISTORICAL_TOOLS:
            continue
        if (len(relative.parts) == 1 and relative.suffix in {'.py', '.bat', '.ps1'}
                or name == 'README.md' or name == '.gitignore' or name in SOURCE_BUILD_FILES
                or name in REQUIRED or name in {'packpilot-tests.json', 'packpilot-package.json', 'update-policy.json', 'assets/keys/package-pilotage-update.pub', 'package-pilotage-update.pub', 'PACKAGE_INFO.json'}
                or (relative.parts[:2] == ('.github', 'workflows') and relative.suffix in {'.yml', '.yaml'})
                or name in package_files
                or relative.parts[0] in {'assets', 'docs', 'metadata', 'tests', 'tools'}):
            selected[name] = info['sha256']
    if not REQUIRED.issubset(selected):
        raise ValueError('Gerekli paket dosyaları eksik')
    if (source / 'windows-build.json').exists() and not SOURCE_BUILD_FILES.issubset(selected):
        raise ValueError('PackPilot’un Windows derleme tarifi eksik.')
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
    info_path = source / 'metadata' / 'PACKAGE_INFO.json'
    if not info_path.is_file():
        info_path = source / 'PACKAGE_INFO.json'
    ver_path = source / 'metadata' / 'VERSION.txt'
    if not ver_path.is_file():
        ver_path = source / 'VERSION.txt'
    check_identity(ver_path.read_text(encoding='utf-8'),
                   json.loads(info_path.read_bytes()), args.version)
    if args.test:
        env = {**os.environ, 'QT_QPA_PLATFORM': 'offscreen', 'PYTEST_DISABLE_PLUGIN_AUTOLOAD': '1'}
        with tempfile.TemporaryDirectory(dir=source.parent) as temporary:
            return subprocess.run([sys.executable, str(source / 'tools/run_audit_tests.py'),
                                   '-v', *TEST_FILES, '--basetemp', str(Path(temporary) / 'pytest')],
                                  cwd=source, env=env, check=False).returncode
    from signed_code_overlay import package_python_files
    for path in [*source.glob('*.py'), *package_python_files(source)]:
        compile(path.read_bytes(), str(path), 'exec')
    print('Python dosyaları ve sürüm bilgileri doğrulandı.')
    if args.output:
        package(source, args.output, args.version)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
