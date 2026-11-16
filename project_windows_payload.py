"""A PowerShell project can supply a fresh dist tree without owning a Setup recipe."""

import json
from pathlib import Path
import re
from uuid import UUID

from local_source_prepare import _path_has_link_component
from source_windows_recipe import SCRIPT_PATHS, declared_version_parameter, literal_script_version


def parse_contract(raw, *, neutral=False):
    config = json.loads(raw)
    if not neutral and (not isinstance(config, dict) or 'windows_build' not in config):
        return None
    build = config if neutral else config['windows_build']
    keys = {'executable', 'uninstall_data_files', 'app_id'} if neutral else {'executable', 'uninstall_data_files'}
    if not isinstance(build, dict) or set(build) - keys:
        raise ValueError('windows_build yapılandırması geçersiz.')
    executable = build.get('executable', '')
    if (not isinstance(executable, str)
            or (not executable and not neutral)
            or (executable and not re.fullmatch(r'[\w .()+-]+\.exe', executable, re.I))):
        raise ValueError('executable, dist içindeki ana EXE adı olmalı.')
    files = build.get('uninstall_data_files', [])
    if (not isinstance(files, list) or any(not isinstance(name, str)
            or not re.fullmatch(r'[\w-][\w .-]*', name)
            or name.casefold() == executable.casefold()
            or name.lower().endswith(('.exe', '.dll'))
            or name.rstrip(' .') != name
            or re.fullmatch(r'(?i)(con|prn|nul|aux|com[1-9]|lpt[1-9])(?:\..*)?', name)
            for name in files) or len({name.casefold() for name in files}) != len(files)):
        raise ValueError('Kaldırılacak veriler için dist içindeki kesin dosya yollarını kullanın.')
    app_id = build.get('app_id')
    if app_id is not None:
        try:
            app_id = str(UUID(app_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError('windows-build.json içindeki app_id kalıcı bir GUID olmalı.') from exc
    return {'executable': executable, 'uninstall_data_files': files,
            'app_id': app_id, 'neutral': neutral}


def discover(source):
    plan = None
    for filename, neutral in (('windows-build.json', True), ('packpilot-package.json', False)):
        config = source / filename
        if config.is_symlink() or (config.exists() and
                (not config.is_file() or _path_has_link_component(config) or config.stat().st_size > 128 * 1024)):
            raise ValueError('Proje paket yapılandırması güvenli biçimde okunamadı.')
        if config.is_file():
            plan = parse_contract(config.read_text(encoding='utf-8-sig'), neutral=neutral)
            if plan is not None:
                break
    scripts = [source / name for name in SCRIPT_PATHS if (source / name).is_file()]
    if not scripts and plan is None:
        return None
    if len(scripts) != 1 or _path_has_link_component(scripts[0]):
        raise ValueError('Paket için tek bir build-windows.ps1 gerekiyor.')
    if plan is None:
        plan = parse_contract('{}', neutral=True)
    plan['script'] = scripts[0]
    if plan['neutral']:
        if scripts[0].stat().st_size > 128 * 1024:
            raise ValueError('Windows derleme betiği boyut sınırını aşıyor.')
        text = scripts[0].read_text(encoding='utf-8-sig')
        plan['version_parameter'] = declared_version_parameter(text)
        plan['source_version'] = literal_script_version(text)
        if not plan['source_version'] and plan['version_parameter'] != 'Version':
            from generic_windows_setup import resolve_version
            try:
                plan['source_version'] = resolve_version(source, '')
            except ValueError:
                pass
    return plan


def build(source, plan, version, env, *, run):
    import shutil
    from build_receipt import verify_windows_pe

    powershell = shutil.which('powershell.exe')
    if not powershell:
        raise ValueError('Windows derlemesi için PowerShell gerekli.')
    dist = source / 'dist'
    if dist.exists() or _path_has_link_component(dist):
        raise ValueError('Windows betiği temiz bir dist klasörü üretmeli.')
    command = [powershell, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned',
               '-File', str(plan['script'])]
    if plan['neutral'] and plan['version_parameter'] == 'Version':
        command.extend(('-Version', version))
    elif not plan['neutral']:
        env = {**env, 'PACKPILOT_TARGET_VERSION': version}
    elif not plan['source_version'] or version != plan['source_version']:
        raise ValueError('Bu proje sürüm değişikliğini desteklemiyor. Kaynak sürümü: '
                         + (plan['source_version'] or 'belirlenemedi'))
    run(command, source, env=env, timeout=2400)
    if _path_has_link_component(dist) or not dist.is_dir():
        raise ValueError('Windows betiği dist klasörünü üretmedi.')
    executable = plan['executable']
    if not executable:
        candidates = [path for path in dist.iterdir() if path.is_file() and path.suffix.lower() == '.exe']
        if len(candidates) != 1:
            raise ValueError('dist içinde tek bir ana EXE olmalı. Birden fazla EXE varsa windows-build.json içinde executable belirtin.')
        executable = candidates[0].name
    exe = dist / executable
    if any(name.casefold() == exe.name.casefold() for name in plan['uninstall_data_files']):
        raise ValueError('Ana EXE, kaldırma veri dosyası olarak bildirilemez.')
    if _path_has_link_component(exe) or not exe.is_file():
        raise ValueError('Windows betiği dist içinde belirtilen ana EXE’yi üretmedi.')
    verify_windows_pe(exe)
    if plan['neutral']:
        from source_postbuild_bridge import verify_setup_version_information
        verify_setup_version_information(exe, {'version': version}, app_executable=True)
    return exe, dist
