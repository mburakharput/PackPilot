"""Run a reviewed Kapcatch Windows recipe in a disposable source copy."""
import hashlib
import json
import os
import re
from contextlib import contextmanager
from pathlib import Path
import shutil
from uuid import UUID

from local_source_prepare import _path_has_link_component
from path_safety import resolve_existing

NAME = 'Kapcatch'
VERSION = '0.3.0'
APP_ID = '7B3EA4F8-B6B6-45D5-AB29-9DE4F1E26518'
RECIPE = 'installer/build-windows.ps1'
SETUP = 'installer/Kapcatch-Windows.iss'
REVIEWED_FILES = {
    RECIPE: 'b9e674fda8893217543d5cbc56b22641fd4d9bbf56a2d4db47e2b662b03e1478',
    SETUP: '0cbce53ef5d3f45851b8811391b2517ed4f215d7929421366e2fdf437e2bf270',
}
OUTPUT = 'release/Kapcatch-Setup-0.3.0.exe'
VERIFY = 'installer/verify-source.ps1'
VERSION_PATTERN = r'[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}(?:-rc[1-9][0-9]{0,4})?'
REVIEWED_TEMPLATES = (
    {RECIPE: 'cc4969f550331dacce65269d2d5b683661499e87bd34e67e8280c8e6869374f5',
     SETUP: 'e912d71baf84f6ea38d2a6522e949075f96d94afe07af7a55efcebb2f468fec4'},
    {RECIPE: '869add449662e971eb656e907fad011aefc474a2f6786b70d7d3b73c03c77024',
     SETUP: '2802ef788d06f742b2b022ad082deeef4c4caf16833a880bffb3077b8f98cdc4',
     VERIFY: '66847894e5241d1b45280f6a2738e5c12da553f6cbb33b6677bca00be9efc55f'},
)
PAYLOAD = (
    'build-windows/desktop/Kapcatch.exe',
    'build-windows/motor/prism-motor.exe',
    'build-windows/motor/prism-native-host.exe',
    'build-windows/motor/ffmpeg.exe',
    'build-windows/motor/ffprobe.exe',
    'build-windows/motor/deno.exe',
)


def project_file(root, name):
    path = root / name
    if _path_has_link_component(path) or not path.is_file():
        raise ValueError('Kapcatch dosyası eksik veya bağlantı içeriyor: ' + name)
    resolved = resolve_existing(path)
    if not resolved.is_relative_to(root):
        raise ValueError('Kapcatch dosyası çalışma kopyasının dışında: ' + name)
    return resolved


def release_versions(version):
    if not isinstance(version, str) or not re.fullmatch(VERSION_PATTERN, version):
        raise ValueError('Kapcatch kaynak sürümü geçersiz.')
    core, _, rc = version.partition('-')
    return core, core + ('-' + rc.upper() if rc else ''), core + (' ' + rc.upper() if rc else '')


def recipe_digest(path, name, version):
    _, label, display = release_versions(version)
    data = path.read_bytes().replace(b'\r\n', b'\n')
    if b'<version>' in data:
        raise ValueError('Kapcatch derleme tarifi değişmiş ve yeniden incelenmeli: ' + name)
    # Replace only literal version fields at their expected positions. Everything
    # else, including delegated commands and setup directives, stays in the digest.
    if name == SETUP:
        data = data.replace(f'#define MyAppVersion "{display}"\n'.encode(), b'#define MyAppVersion "<version>"\n')
        data = data.replace(f'OutputBaseFilename=Kapcatch-Setup-{label}\n'.encode(),
                            b'OutputBaseFilename=Kapcatch-Setup-<version>\n')
    elif name == RECIPE:
        data = data.replace(f"$manifest = [ordered]@{{ version='{version}'; files=$payloadHashes }}\n".encode(),
                            b"$manifest = [ordered]@{ version='<version>'; files=$payloadHashes }\n")
        data = data.replace(f'Write-Host "Windows installer: $root\\release\\Kapcatch-Setup-{label}.exe"'.encode(),
                            b'Write-Host "Windows installer: $root\\release\\Kapcatch-Setup-<version>.exe"')
    return hashlib.sha256(data).hexdigest()


def reviewed_recipe(source, profile):
    if (profile.get('name'), profile.get('recipe')) != (NAME, RECIPE):
        raise ValueError('Bu çok bileşenli Windows tarifi için doğrulanmış derleme desteği yok.')
    version = profile.get('version')
    release_versions(version)

    def digest(name, normalize):
        path = project_file(source, name)
        if path.stat().st_size > 128 * 1024:
            raise ValueError('Kapcatch derleme tarifi değişmiş ve yeniden incelenmeli: ' + name)
        return recipe_digest(path, name, version) if normalize else hashlib.sha256(path.read_bytes()).hexdigest()

    for template in REVIEWED_TEMPLATES:
        if all(digest(name, True) == expected for name, expected in template.items()):
            return VERIFY in template
    if version == VERSION and all(digest(name, False) == expected for name, expected in REVIEWED_FILES.items()):
        return False
    raise ValueError('Kapcatch derleme tarifi değişmiş ve yeniden incelenmeli.')


def validate_recipe(source, profile, args, *, use_source_identity=False):
    reviewed_recipe(source, profile)
    if use_source_identity:
        # The reviewed recipe owns identity; the form can still contain
        # suggestions from another source or from a repository address.
        args.name = profile['name']
        args.publisher = profile['publisher']
        args.version = profile['version']
        args.app_id = profile['app_id']
    version = profile['version']
    core, _, _ = release_versions(version)
    if args.package_format == 'portable':
        raise ValueError('Kapcatch bileşenleri birlikte kurulur. Çıktı biçimi olarak Windows Setup seçin.')
    if args.name != NAME or (args.version and args.version not in (version, core)) or (args.publisher and args.publisher != NAME):
        raise ValueError(f'Kapcatch kurulum tarifi Kapcatch adı, Kapcatch yayıncısı ve {version} kaynak sürümünü kullanır.')
    app_id = getattr(args, 'app_id', '')
    if app_id and UUID(app_id) != UUID(APP_ID):
        raise ValueError('Kapcatch kurulum tarifinin uygulama kimliği değiştirilemez.')
    for dirname in ('release', 'build-windows'):
        if (source / dirname).exists():
            raise ValueError('Kapcatch derlemesi için hazır çıktı içermeyen kaynak seçin: ' + dirname)
    return APP_ID


def find_tools():
    from generic_windows_setup import installer_compiler
    tools = {name: shutil.which(name) for name in
             ('powershell.exe', 'npm.cmd', 'node.exe', 'ffmpeg.exe', 'ffprobe.exe', 'deno.exe')}
    missing = [name for name, path in tools.items() if not path]
    if missing:
        raise ValueError('Kapcatch derleme araçları eksik: ' + ', '.join(missing))
    tools['ISCC.exe'] = installer_compiler('setup')
    return tools


@contextmanager
def generated_specs(source):
    """Keep original profile-only specs outside PyInstaller's generated outputs."""
    paths = [source / name for name in ('desktop/Kapcatch.spec', 'native-messaging/prism-native-host.spec')]
    originals = {}
    for path in paths:
        if _path_has_link_component(path):
            raise ValueError('Kapcatch spec yolu bağlantı içeremez.')
        if path.is_file():
            with path.open('rb') as stream:
                data = stream.read(128 * 1024 + 1)
            if len(data) > 128 * 1024:
                raise ValueError('Kapcatch spec dosyası boyut sınırını aşıyor.')
            originals[path] = data
    try:
        for path in originals:
            path.unlink()
        yield
    finally:
        for path in paths:
            if _path_has_link_component(path):
                raise ValueError('Üretilen Kapcatch spec yolu bağlantı içeremez.')
            if path.exists():
                path.unlink()
            if path in originals:
                path.write_bytes(originals[path])


def build_setup(source, work, env, metadata, *, run, python_cmd, tools):
    from build_receipt import verify_windows_pe
    from packaging_contract import pe_architecture, verify_pe_metadata

    core, label, _ = release_versions(metadata['version'])
    virtualenv = work / 'kapcatch-python'
    run([*python_cmd, '-m', 'venv', str(virtualenv)], work, env=env, timeout=300)
    python = virtualenv / 'Scripts' / 'python.exe'
    if not python.is_file():
        raise ValueError('Kapcatch için geçici Python ortamı oluşturulamadı.')
    paths = [str(python.parent), *(str(Path(path).parent) for path in tools.values())]
    child_env = {**env, 'PATH': os.pathsep.join([*dict.fromkeys(paths), env.get('PATH', '')]),
                 'VIRTUAL_ENV': str(virtualenv), 'PYTHONNOUSERSITE': '1', 'PIP_REQUIRE_VIRTUALENV': 'true',
                 'PIP_CACHE_DIR': str(work / 'pip-cache'), 'npm_config_cache': str(work / 'npm-cache'),
                 'PYINSTALLER_CONFIG_DIR': str(work / 'pyinstaller-cache'),
                 'PSModulePath': str(Path(tools['powershell.exe']).parent / 'Modules')}
    child_env.pop('PYTHONHOME', None)
    child_env.pop('PYTHONPATH', None)
    try:
        with generated_specs(source):
            run([tools['powershell.exe'], '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned',
                 '-File', str(project_file(source, RECIPE))], source, env=child_env, timeout=2400)
    finally:
        # These generated public CA bundles can be removed after compilation.
        # The copy already embedded in the Setup is untouched.
        certificates = re.compile(rb'-----BEGIN CERTIFICATE-----\r?\n'
                                  rb'[A-Za-z0-9+/=\r\n]+-----END CERTIFICATE-----')
        for bundle in (
            virtualenv / 'Lib/site-packages/pip/_vendor/certifi/cacert.pem',
            virtualenv / 'Lib/site-packages/certifi/cacert.pem',
            source / 'prism-engine/dist/prism-motor/_internal/certifi/cacert.pem',
            source / 'build-windows/motor/_internal/certifi/cacert.pem',
        ):
            if bundle.is_file() and not _path_has_link_component(bundle):
                with bundle.open('rb') as stream:
                    pem = stream.read(1024 * 1024 + 1)
                remainder, count = certificates.subn(b'', pem)
                if (len(pem) <= 1024 * 1024 and count and b'PRIVATE KEY' not in pem.upper()
                        and all(not line.strip() or line.startswith(b'#') for line in remainder.splitlines())):
                    bundle.unlink()

    for name in PAYLOAD:
        verify_windows_pe(project_file(source, name))
    manifest_path = project_file(source, 'build-windows/extension/manifest.json')
    if manifest_path.stat().st_size > 128 * 1024:
        raise ValueError('Kapcatch eklenti manifesti boyut sınırını aşıyor.')
    manifest = json.loads(manifest_path.read_text(encoding='utf-8-sig'))
    if (not isinstance(manifest, dict) or manifest.get('manifest_version') != 3
            or manifest.get('version') != core or manifest.get('name') != NAME):
        raise ValueError('Derlenen Kapcatch eklenti kimliği doğrulanamadı.')
    project_file(source, 'build-windows/extension/src/popup/index.html')
    runtime = source / 'build-windows/motor/_internal'
    if _path_has_link_component(runtime) or not runtime.is_dir() or not any(runtime.iterdir()):
        raise ValueError('Kapcatch motorunun çalışma zamanı dosyaları eksik.')
    desktop = project_file(source, PAYLOAD[0])
    artifact = project_file(source, f'release/Kapcatch-Setup-{label}.exe')
    verify_windows_pe(artifact)
    metadata['architecture'] = pe_architecture(desktop)
    metadata['format'] = 'setup'
    return artifact, verify_pe_metadata(desktop, {**metadata, 'version': core})
