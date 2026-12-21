#!/usr/bin/env python3
"""RunDows / İzrota: local validation and deliberately NON-PUBLISHING test builds."""
import sys as _pp_sys; from pathlib import Path as _pp_Path
_pp_mod = str(_pp_Path(__file__).resolve().parents[2] / 'packpilot_core' / 'modules')
if _pp_mod not in _pp_sys.path: _pp_sys.path.insert(0, _pp_mod)
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from build_recipes import inspect_recipe, KINDS

IZROTA_FILES = (
    'manifest.json', 'background.js', 'popup.html', 'popup.css', 'popup.js',
    'ui.js', 'assistant.js', 'page-bridge.js', 'finder-core.js',
    'finder.js', 'finder-background.js', 'catalog-links.js',
)
VERSION = re.compile(r'\d+\.\d+\.\d+(?:\.\d+)?\Z')


def safe_file(source, name):
    """Forbid traversal, absolute paths, and symlink escape from the source tree."""
    if not isinstance(name, str) or not name or '\\' in name:
        raise ValueError(f'Geçersiz dosya yolu: {name!r}')
    path = PurePosixPath(name)
    if path.is_absolute() or any(part in ('.', '..') for part in name.split('/')):
        raise ValueError(f'Güvensiz dosya yolu: {name}')
    result = source.joinpath(*path.parts)
    if not result.resolve().is_relative_to(source.resolve()) or not result.is_file():
        raise ValueError(f'Eksik veya kaynak dışında dosya: {name}')
    return result


def izrota_files(source, expected_version=None):
    manifest = json.loads(safe_file(source, 'manifest.json').read_text(encoding='utf-8-sig'))
    version = manifest.get('version')
    if manifest.get('manifest_version') != 3 or not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError('Geçersiz manifest_version veya sürüm')
    if expected_version and version != expected_version:
        raise ValueError(f'Sürüm uyuşmuyor: {version} != {expected_version}')
    popup = safe_file(source, 'popup.html').read_text(encoding='utf-8-sig')
    if not re.search(r'<span\s+class=["\']version["\']\s*>\s*'+re.escape(version)+r'\s*</span>', popup):
        raise ValueError('Popup / manifest sürümü uyuşmuyor')
    required = set(IZROTA_FILES)
    required.update(manifest['icons'].values())
    action = manifest['action']
    required.add(action['default_popup'])
    required.update(action.get('default_icon', {}).values())
    required.add(manifest['background']['service_worker'])
    for entry in manifest.get('content_scripts', []):
        required.update(entry.get('js', []))
        required.update(entry.get('css', []))
    for entry in manifest.get('web_accessible_resources', []):
        for item in entry.get('resources', []):
            if '*' in item or '?' in item:
                # Glob resources must be separately reviewed; do not silently omit.
                raise ValueError(f'Wildcard kaynak için açık dosya listesi gerekli: {item}')
            required.add(item)
    if (source / 'icons').is_dir():
        for icon in (source / 'icons').rglob('*'):
            if icon.is_file():
                required.add(icon.relative_to(source).as_posix())
    for name in required:
        safe_file(source, name)
    return version, sorted(required)


def izrota(source, package=False, expected_version=None, output=None):
    version, files = izrota_files(source, expected_version)
    print(f'İzrota {version}: {len(files)} dosya doğrulandı.')
    if not package:
        return None
    output = (output or source / 'dist').resolve()
    output.mkdir(parents=True, exist_ok=True)
    target = output / f'Izrota-{version}-Chrome-Edge-TEST.zip'
    with tempfile.TemporaryDirectory(prefix='izrota-test-', dir=output) as temp:
        tmp = Path(temp) / target.name
        with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for name in files:
                archive.write(safe_file(source, name), name)
        with zipfile.ZipFile(tmp) as archive:
            if archive.testzip() is not None or set(archive.namelist()) != set(files):
                raise ValueError('ZIP bütünlük doğrulaması başarısız')
        digest = hashlib.sha256(tmp.read_bytes()).hexdigest()
        tmp.replace(target)  # Existing valid package is not touched until success.
        (output / 'SHA256SUMS-TEST.txt').write_text(f'{digest}  {target.name}\n', encoding='ascii')
    print(f'TEST paketi: {target}\nSHA-256: {digest}')
    return target



def eokul(source, package=False, expected_version=None, output=None):
    """Prepare a local TEST ZIP from the tracked extension assets, never release."""
    manifest = json.loads(safe_file(source, 'manifest.json').read_text(encoding='utf-8-sig'))
    version = manifest.get('version')
    if manifest.get('manifest_version') != 3 or not isinstance(version, str) or not VERSION.fullmatch(version):
        raise ValueError('Geçersiz E-Okul manifest sürümü')
    if expected_version and expected_version != version:
        raise ValueError(f'Sürüm uyuşmuyor: {version} != {expected_version}')
    required = {'manifest.json'}
    def collect(value):
        if isinstance(value, str):
            required.add(value)
        elif isinstance(value, dict):
            for item in value.values():
                collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)
    collect(manifest.get('icons', {}))
    action = manifest.get('action', {})
    collect(action.get('default_icon', {}))
    collect(action.get('default_popup', []))
    collect(manifest.get('background', {}).get('service_worker', []))
    for item in manifest.get('content_scripts', []):
        collect(item.get('js', []))
        collect(item.get('css', []))
    for item in manifest.get('web_accessible_resources', []):
        for name in item.get('resources', []):
            if '*' in name or '?' in name or '[' in name:
                raise ValueError('Wildcard web_accessible_resources: manuel kontrol gerekli: ' + name)
            required.add(name)
    # Extra root-level extension assets are pulled only when explicitly tracked by git.
    if source.with_name(source.name + '.local-source.json').is_file():
        from local_source_prepare import verify_prepared_project, _file_manifest
        verify_prepared_project(source, 'e-okul-yardimcisi')
        tracked = set(_file_manifest(source)[0])
    else:
        listing = subprocess.run(['git', '-C', str(source), 'ls-files', '-z'],
            capture_output=True, check=True, timeout=30).stdout
        tracked = {item.decode('utf-8') for item in listing.split(b'\0') if item}
    allowed = {'.js', '.css', '.html', '.json', '.png', '.svg', '.jpg', '.jpeg', '.gif', '.webp', '.woff', '.woff2'}
    files = {name for name in tracked if Path(name).suffix.lower() in allowed
             and not any(part.startswith('.') or part in {'tests', 'test', 'dist', 'build', '__pycache__', 'node_modules'} for part in Path(name).parts)
             and (Path(name).suffix.lower() != '.json' or name in required)}
    if not required.issubset(files):
        raise ValueError('Manifestin istediği dosyalar Git tarafından izlenmiyor: ' + ', '.join(sorted(required - files)))
    for name in files:
        safe_file(source, name)
    print(f'E-Okul Yardımcısı {version}: {len(files)} dosya doğrulandı.')
    if not package:
        return None
    output = (output or source / 'dist').resolve()
    output.mkdir(parents=True, exist_ok=True)
    target = output / f'E-Okul-Yardimcisi-{version}-Chrome-Edge-TEST.zip'
    with tempfile.TemporaryDirectory(prefix='eokul-test-', dir=output) as temp:
        temporary = Path(temp) / target.name
        with zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for name in sorted(files):
                archive.write(safe_file(source, name), name)
        with zipfile.ZipFile(temporary) as archive:
            if archive.testzip() is not None or set(archive.namelist()) != files:
                raise ValueError('E-Okul ZIP bütünlük kontrolü başarısız')
        digest = hashlib.sha256(temporary.read_bytes()).hexdigest()
        temporary.replace(target)
        (output / 'E-Okul-SHA256SUMS-TEST.txt').write_text(f'{digest}  {target.name}\n', encoding='ascii')
    print(f'TEST paketi: {target}\nSHA-256: {digest}')
    return target

def rundows(source, package=False, expected_version=None, output=None):
    config = json.loads(safe_file(source, 'release-config.json').read_text(encoding='utf-8-sig'))
    version = str(config.get('version', ''))
    if not VERSION.fullmatch(version):
        raise ValueError('RunDows sürümü geçersiz')
    if expected_version and version != expected_version:
        raise ValueError(f'Sürüm uyuşmuyor: {version} != {expected_version}')
    for name in ('Windows_Kurulum_Olustur.ps1', 'installer/rundows.iss', 'requirements.txt', 'main.py'):
        safe_file(source, name)
    if not (source / 'tests').is_dir():
        raise ValueError('RunDows tests klasörü eksik')
    print(f'RunDows {version}: kaynaklar doğrulandı.')
    if package:
        if sys.platform != 'win32':
            raise RuntimeError('RunDows EXE derlemesi Windows gerektirir')
        from installer_policy import validate_inno_setup
        validate_inno_setup(source / 'installer' / 'rundows.iss', app_name='RunDows')
        # Existing project script runs tests; never bypass them.
        subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-File', str(source / 'Windows_Kurulum_Olustur.ps1')], cwd=source, check=True)
        print('Yerel kurulum oluşturuldu; imzalanmadı veya yayımlanmadı.')
    return None


OTHER_APPS = {
    'ogretmen-asistani', 'video-rip-studio',
}


def windows_project(source, app, package=False, expected_version=None, output=None):
    from windows_build import SUPPORTED, build_test, plan
    if app not in SUPPORTED:
        raise ValueError('Desteklenmeyen proje')
    if not package:
        existing, missing = inspect_recipe(source, app)
        print('Bulunan tarifler:', ', '.join(existing))
        if missing:
            raise ValueError('Eksik dosyalar: ' + ', '.join(missing))
        config = json.loads(safe_file(source, 'release-config.json').read_text(encoding='utf-8-sig'))
        version = str(config.get('version', ''))
        if not VERSION.fullmatch(version) or (expected_version and version != expected_version):
            raise ValueError('Sürüm doğrulanamadı')
        print(f'{app}: kaynak ve sürüm kontrolü başarılı; test/derleme henüz çalıştırılmadı.')
        return None
    build_test(source, app, expected_version)
    return None


def paranoya(source, package=False, expected_version=None, output=None):
    """Fail closed: retired name-specific builder is not an authorized recipe.

    User-registered applications instead use the reviewed, technology-based
    common_local_build -> generic_exe path. This legacy CLI cannot provide the
    generic job's source/test/receipt evidence or explicit authorization.
    """
    raise ValueError(
        'Eski ParaNoya özel derlemesi kaldırıldı. Uygulamayı Uygulamalarım içinden '
        'seçip ortak kaynak incelemesi, test ve derleme işlemini başlatın.'
    )


def source_check(source, app, package=False, expected_version=None, output=None, local_copy=False):
    """Non-mutating checks for projects without verified build recipes."""
    if app not in OTHER_APPS:
        raise ValueError('Bilinmeyen uygulama')
    if package:
        raise ValueError('Bu uygulama için doğrulanmış paketleme tarifi henüz yok')
    has_git = (source / '.git').exists()
    if not has_git and not local_copy:
        raise ValueError('Git çalışma klasörü bulunamadı; doğru yerel depoyu seçin')
    if has_git:
        result = subprocess.run(['git', '-C', str(source), 'status', '--short'],
                                 capture_output=True, text=True, check=True, timeout=15)
        branch = subprocess.run(['git', '-C', str(source), 'branch', '--show-current'],
                                capture_output=True, text=True, check=True, timeout=15).stdout.strip()
        print(f'{app}: Git çalışma klasörü bulundu; dal: {branch or "(ayrık HEAD)"}')
        print('Yerel değişiklikler var.' if result.stdout.strip() else 'Çalışma ağacı temiz.')
    else:
        print(f'{app}: Git metadata içermeyen yalıtılmış yerel kaynak kopyası.')
        print('Kaynak commit pinlenmedi; bu kontrol yayın kaynağı kanıtı değildir.')
    if expected_version:
        if app != 'ogretmen-asistani':
            raise ValueError('Bu projede seçilen kaynak türü için sürüm güvenle doğrulanamıyor')
        from application_profiles import inspect_profile
        profile = inspect_profile(app, source)
        versions = profile.get('declared_versions', {})
        if not versions or any(value != expected_version for value in versions.values()):
            raise ValueError('Öğretmen Asistanı yerel kaynak sürümleri uyuşmuyor')
        print('Builder ve Inno Setup sürümü eşleşti:', expected_version)
    existing, missing = inspect_recipe(source, app)
    print('Proje tipi:', KINDS[app])
    print('Bulunan tarif dosyaları:', ', '.join(existing) or '(yok)')
    if missing:
        print('Eksik tarif dosyaları:', ', '.join(missing))
    from special_preflight import inspect, PreflightError
    for item in inspect(source, app):
        print(item)
    print('Bu ön kontrol, testlerin geçtiği veya paketin üretilebildiği anlamına gelmez.')
    print('Paketleme komutu doğrulanana kadar EXE / ZIP üretimi devre dışı.')
    return None


def main(argv=None):
    parser = argparse.ArgumentParser(description='Yerel doğrulama / TEST paketleme; GitHub Actions, imza ve yayın YOK.')
    parser.add_argument('--app', choices=['izrota', 'e-okul-yardimcisi', 'rundows', 'paranoya', *sorted(OTHER_APPS), 'mediasist', 'playlist-studio', 'kanalizasyon', 'mizansen'], required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--package', action='store_true', help='TEST paketi oluştur')
    parser.add_argument('--expected-version', help='Beklenen sürüm: eşleşmezse dur')
    parser.add_argument('--output', type=Path, help='İzrota test paketi çıktı klasörü')
    parser.add_argument('--local-copy', action='store_true',
                        help='Git metadata içermeyen, yönetilen yalıtılmış kaynak kopyası')
    args = parser.parse_args(argv)
    source = args.source.resolve()
    if not source.is_dir():
        parser.error('Kaynak klasörü bulunamadı')
    if args.output and args.app not in {'izrota', 'e-okul-yardimcisi'}:
        parser.error('--output yalnızca tarayıcı eklentilerinde desteklenir')
    try:
        return {'izrota': izrota, 'e-okul-yardimcisi': eokul, 'rundows': rundows, 'paranoya': paranoya,
                **{name: (lambda src, pkg, ver, out, n=name: windows_project(src, n, pkg, ver, out)) for name in ('mediasist', 'playlist-studio', 'kanalizasyon', 'mizansen')},
                     **{name: (lambda src, pkg, ver, out, n=name: source_check(src, n, pkg, ver, out, args.local_copy))
                   for name in OTHER_APPS}}[args.app](source, args.package, args.expected_version, args.output)
    except (ValueError, FileNotFoundError, KeyError, TypeError, RuntimeError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f'HATA: {exc}\n')


if __name__ == '__main__':
    main()
