"""Reviewed app-specific packaging contracts; metadata never grants publish approval."""
from project_registry import registry_path
import json
import os
import re
import shutil
import sys
from pathlib import Path
from path_safety import reject_reparse_path, resolve_existing

PROFILES = {
    'rundows': {
        'label': 'RunDows',
        'engine': 'PowerShell + PyInstaller + Inno Setup',
        'build_entrypoint': 'Windows_Kurulum_Olustur.ps1',
        'installer_recipe': 'installer/rundows.iss',
        'version_sources': ('release-config.json', 'main.py:APP_VERSION'),
        'update_contract': 'Ed25519 signed update manifest',
        'windows_acceptance_required': True,
        'release_enabled': False,
    },
    'ogretmen-asistani': {
        'label': 'Öğretmen Asistanı',
        'engine': 'Next.js standalone + PowerShell + Inno Setup',
        'build_entrypoint': 'desktop/build-windows.ps1',
        'installer_recipe': 'desktop/setup.iss',
        'version_sources': ('desktop/build-windows.ps1', 'desktop/setup.iss'),
        'update_contract': 'Migration/update contract not validated for managed release',
        'windows_acceptance_required': True,
        'release_enabled': False,
        'alternate_candidate': 'Electron Builder NSIS migration candidate; upgrade evidence does not authorize release',
    },
}


def _read_json(path):
    if path.is_symlink() or not path.is_file():
        return None
    try:
        value = json.loads(path.read_text(encoding='utf-8-sig'))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None
    return value if isinstance(value, dict) else None


def _read_text(path):
    if path.is_symlink() or not path.is_file():
        return ''
    try:
        return path.read_text(encoding='utf-8-sig')
    except (OSError, UnicodeError):
        return ''


def _match(pattern, text):
    found = re.search(pattern, text, re.IGNORECASE | re.MULTILINE)
    return found.group(1).strip() if found else None


def _observed_identity(root):
    config = _read_json(root / 'release-config.json') or {}
    package = _read_json(root / 'package.json') or {}
    main_text = _read_text(root / 'main.py')
    build_text = _read_text(root / 'Windows_Kurulum_Olustur.ps1')
    teacher_build = _read_text(root / 'desktop' / 'build-windows.ps1')
    installer_path = next((path for path in (
        root / 'installer' / 'rundows.iss', root / 'desktop' / 'setup.iss')
        if path.is_file() and not path.is_symlink()), None)
    installer_text = _read_text(installer_path) if installer_path else ''
    installer_version = (_match(r'^\s*#define\s+AppVersion\s+["\']([^"\']+)', installer_text)
                         or _match(r'^\s*AppVersion\s*=\s*["\']?([^"\'\r\n}]+)', installer_text))
    return {
        'application_id': _match(r'^\s*AppId\s*=\s*\{\{?([0-9a-f-]{36})', installer_text),
        'installer_name': _match(r'^\s*AppName\s*=\s*(.+)$', installer_text),
        'installer_version': installer_version,
        'package_name': package.get('name') if isinstance(package.get('name'), str) else None,
        'package_version': package.get('version') if isinstance(package.get('version'), str) else None,
        'release_config_version': config.get('version') if isinstance(config.get('version'), str) else None,
        'source_version': _match(r'^\s*APP_VERSION\s*=\s*["\']([^"\']+)', main_text),
        'builder_version': (_match(r'^\s*\$version\s*=\s*["\']([^"\']+)', build_text)
                            or _match(r'^\s*\$version\s*=\s*["\']([^"\']+)', teacher_build)),
        'release_repository': config.get('repository') if isinstance(config.get('repository'), str) else None,
        'asset_prefix': config.get('asset_prefix') if isinstance(config.get('asset_prefix'), str) else None,
        'tag_prefix': config.get('tag_prefix') if isinstance(config.get('tag_prefix'), str) else None,
        'trusted_update_key_present': isinstance(config.get('signing_public_key'), str),
    }


def inspect_profile(app, source):
    """Return a profile plus observed recipe presence without executing build code."""
    from pathlib import Path

    root = reject_reparse_path(Path(source).expanduser())
    # The shared path guard already normalizes the absolute path and checks
    # every extant component for reparse points. Avoid resolving the final
    # handle a second time: Windows may reject GetFinalPathNameByHandle for
    # sandboxed temp roots even after the safe lexical walk has succeeded.
    try:
        if not root.is_dir():
            raise ValueError('Kaynak klasörü bulunamadı veya erişilemiyor.')
    except OSError as exc:
        raise ValueError('Kaynak klasörü güvenle doğrulanamadı.') from exc
    profile = PROFILES.get(app)
    if profile is None:
        from build_recipes import KINDS, RECIPES
        from github_sync import REPOSITORIES
        if app in RECIPES or app in REPOSITORIES:
            from technology_detection import detect_project
            detected = detect_project(root)
            engines = detected['engine_candidates']
            problems = ['Uygulamaya özel yayın/güncelleme sözleşmesi bu profilde doğrulanmadı']
            if not engines:
                problems.append('Kaynakta tanınan bir derleme motoru bulunamadı')
            recipe_entry = (RECIPES.get(app, (None,))[0])
            try:
                from project_registry import load
                custom = next((item for item in load(registry_path())
                               if item['id'] == app and item['enabled']), None)
            except (OSError, ValueError, TypeError):
                custom = None
            if custom and custom.get('recipe'):
                recipe_entry = custom['recipe'].get('entry')
            return {
                'app': app,
                'label': custom.get('name', app) if custom else app,
                'engine': KINDS.get(app, detected['primary']),
                'engine_candidates': engines,
                'build_entrypoint': recipe_entry,
                'installer_recipe': (detected['installer_recipes'][0]
                                     if detected['installer_recipes'] else None),
                'update_contract': 'Application-specific update contract requires review',
                'known_profile': True,
                'build_route_authorized': False,
                'release_enabled': False,
                'problems': problems,
            }
        return {
            'app': app,
            'known_profile': False,
            'build_route_authorized': False,
            'release_enabled': False,
            'problems': ['Uygulamaya özel doğrulanmış paketleme profili yok'],
        }

    entrypoint = root / profile['build_entrypoint']
    installer = root / profile['installer_recipe']
    problems = []
    if not entrypoint.is_file() or entrypoint.is_symlink():
        problems.append('Kayıtlı derleme betiği eksik veya güvenli değil')
    if not installer.is_file() or installer.is_symlink():
        problems.append('Kayıtlı kurulum tarifi eksik veya güvenli değil')
    if profile['windows_acceptance_required']:
        problems.append('Bu profilde gerçek Windows kurulum/yükseltme kanıtı zorunlu')
    observed = _observed_identity(root)
    version_fields = {
        'release-config.json': 'release_config_version',
        'main.py:APP_VERSION': 'source_version',
        'desktop/build-windows.ps1': 'builder_version',
        'desktop/setup.iss': 'installer_version',
    }
    declared_versions = [observed.get(version_fields[item]) for item in profile['version_sources']]
    if any(not isinstance(version, str) or not version for version in declared_versions):
        problems.append('Kayıtlı sürüm kaynaklarından en az biri okunamadı')
    elif len(set(declared_versions)) > 1:
        problems.append('Uygulama, derleme ve kurulum sürümleri uyuşmuyor')

    return {
        **profile,
        'app': app,
        'known_profile': True,
        'observed_identity': observed,
        'declared_versions': dict(zip(profile['version_sources'], declared_versions)),
        'entrypoint_present': entrypoint.is_file() and not entrypoint.is_symlink(),
        'installer_present': installer.is_file() and not installer.is_symlink(),
        'build_route_authorized': False,
        'release_enabled': False,
        'problems': problems,
    }


def build_command(app, source, version, *, platform=None, which=shutil.which, environ=None):
    """Return the reviewed candidate-build command for an explicitly supported profile."""
    if app != 'ogretmen-asistani':
        raise ValueError('Bu profil için ortak yerel build komutu doğrulanmadı')
    platform = sys.platform if platform is None else platform
    environ = os.environ if environ is None else environ
    if platform != 'win32':
        raise RuntimeError('Öğretmen Asistanı Windows Setup derlemesi Windows gerektirir')

    root = resolve_existing(source)
    profile = inspect_profile(app, root)
    versions = profile.get('declared_versions', {})
    if (not profile.get('entrypoint_present') or not profile.get('installer_present')
            or not version or not versions
            or any(value != version for value in versions.values())):
        raise ValueError('Öğretmen Asistanı sürüm veya Windows kurulum tarifi uyuşmuyor')

    service_url = environ.get('NEXT_PUBLIC_SUPABASE_URL', '')
    publishable_key = environ.get('NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY', '')
    missing = [name for name, value in (
        ('NEXT_PUBLIC_SUPABASE_URL', service_url),
        ('NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY', publishable_key),
    ) if not isinstance(value, str) or not value.strip()]
    if missing:
        raise ValueError(
            'Öğretmen Asistanı için eksik genel yapılandırma: '
            + ', '.join(missing)
            + '. İlgili Supabase projesinin Project URL ve publishable key değerlerini '
              'Paketleme Merkezi başlatılmadan önce Windows ortam değişkenlerine tanımlayın. '
              'service_role/secret anahtarlarını kullanmayın; değerleri kaynak dosyalara veya günlüğe yazmayın.'
        )
    from urllib.parse import urlsplit
    try:
        parsed = urlsplit(service_url.strip())
        valid_url = (parsed.scheme == 'https' and bool(parsed.hostname)
                     and parsed.username is None and parsed.password is None
                     and not parsed.query and not parsed.fragment
                     and not parsed.path.rstrip('/'))
    except ValueError:
        valid_url = False
    if not valid_url or not publishable_key.strip().startswith('sb_publishable_'):
        raise ValueError(
            'Öğretmen Asistanı Supabase yapılandırması geçersiz: '
            'NEXT_PUBLIC_SUPABASE_URL HTTPS proje kökü olmalı; '
            'NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY sb_publishable_ ile başlamalı. '
            'Gizli anahtar, URL veya anahtar değerleri günlükte gösterilmez.'
        )

    powershell = which('powershell.exe')
    if not powershell:
        raise RuntimeError('Windows PowerShell bulunamadı; Öğretmen Asistanı derlemesi durduruldu')
    return [powershell, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
            str(root / profile['build_entrypoint'])]
