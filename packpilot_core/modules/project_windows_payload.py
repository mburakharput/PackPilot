"""A PowerShell project can supply a fresh dist tree without owning a Setup recipe."""

import json
from pathlib import Path
import re
from uuid import UUID

from local_source_prepare import _path_has_link_component
from source_windows_recipe import SCRIPT_PATHS, declared_version_parameter, literal_script_version


def _json_object_without_duplicate_keys(pairs):
    """Reject ambiguous JSON keys rather than allowing last-value-wins bypasses."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Windows derleme tanımında yinelenen JSON alanı var: ' + key)
        result[key] = value
    return result


def parse_contract(raw, *, neutral=False):
    """Validate the declarative payload contract, never execute metadata as code.

    The legacy nested ``packpilot-package.json`` contract is unchanged.  For
    source-owned ``windows-build.json`` we also recognize descriptive metadata
    used by other projects.  It does not grant build/publish privileges.
    """
    try:
        config = json.loads(raw, object_pairs_hook=_json_object_without_duplicate_keys)
    except (TypeError, json.JSONDecodeError) as exc:
        raise ValueError('Windows derleme tanımı geçerli JSON olmalı.') from exc
    if not neutral and (not isinstance(config, dict) or 'windows_build' not in config):
        return None
    build = config if neutral else config['windows_build']
    keys = ({'executable', 'uninstall_data_files', 'app_id', 'schema',
             'application', 'default_mode', 'setup_generated'} if neutral
            else {'executable', 'uninstall_data_files'})
    if not isinstance(build, dict) or set(build) - keys:
        raise ValueError('windows_build yapılandırması geçersiz: tanınmayan alan veya biçim.')

    schema = build.get('schema') if neutral else None
    # The source-owned schema v1 is known; newer versions need an explicit adapter.
    if schema is not None and (type(schema) is not int or schema != 1):
        raise ValueError('windows-build.json desteklenmeyen schema sürümü (desteklenen: 1).')
    application = build.get('application') if neutral else None
    if application is not None and (not isinstance(application, str)
                                    or not application.strip() or len(application) > 160
                                    or any(ord(char) < 32 for char in application)):
        raise ValueError('application geçerli bir uygulama adı olmalı.')
    default_mode = build.get('default_mode') if neutral else None
    if default_mode is not None and (not isinstance(default_mode, str)
                                     or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,39}', default_mode)):
        raise ValueError('default_mode güvenli bir mod etiketi olmalı.')
    setup_generated = build.get('setup_generated') if neutral else None
    if setup_generated is not None and type(setup_generated) is not bool:
        raise ValueError('setup_generated boolean (true/false) olmalı.')

    executable = build.get('executable', '')
    if (not isinstance(executable, str)
            or (not executable and not neutral)
            or (executable and (not re.fullmatch(r'[\w .()+-]+\.exe', executable, re.I)
                                or executable != executable.strip(' .')
                                or re.fullmatch(r'(?i)(con|prn|nul|aux|com[1-9]|lpt[1-9])\..*', executable)))):
        raise ValueError('executable, dist içindeki tek güvenli ana EXE adı olmalı.')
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
            'app_id': app_id, 'neutral': neutral,
            'schema': schema, 'application': application,
            'default_mode': default_mode, 'setup_generated': setup_generated}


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
    from packpilot_core.services.powershell_script_inspector import (
        CANONICAL_SCRIPT_PATHS, discover_build_scripts, inspect_powershell_parameters,
        declared_version_parameter_from_info, parameter_names,
        supports_skip_installer,
    )
    scripts = discover_build_scripts(source)
    if not scripts and plan is None:
        return None
    if len(scripts) != 1 or _path_has_link_component(scripts[0]):
        raise ValueError('Paket için tek bir Windows derleme betiği gerekiyor.')
    script_rel = scripts[0].resolve().relative_to(Path(source).resolve()).as_posix()
    is_canonical = script_rel.casefold() in {c.casefold() for c in CANONICAL_SCRIPT_PATHS}
    # A nested script without an explicit windows-build.json / packpilot-package.json
    # inside a native Rust/Tauri project should not hijack the native Cargo/Tauri adapter
    # with an implicit dist/ layout contract.
    if plan is None and not is_canonical:
        from technology_detection import detect_project
        if detect_project(source).get('primary') in ('rust', 'dotnet', 'cpp', 'go', 'java', 'flutter', 'electron'):
            return None
    if plan is None:
        plan = parse_contract('{}', neutral=True)
    plan['script'] = scripts[0]
    if plan['neutral']:
        if scripts[0].stat().st_size > 128 * 1024:
            raise ValueError('Windows derleme betiği boyut sınırını aşıyor.')
        text = scripts[0].read_text(encoding='utf-8-sig')
        ps_info = inspect_powershell_parameters(text)
        plan['version_parameter'] = declared_version_parameter_from_info(ps_info)
        plan['script_parameters'] = parameter_names(ps_info)
        plan['script_parser'] = ps_info['parser']
        plan['has_cmdlet_binding'] = bool(ps_info.get('has_cmdlet_binding'))
        plan['skip_installer_parameter'] = supports_skip_installer(ps_info)
        plan['source_version'] = literal_script_version(text)
        if not plan['source_version'] and (plan['version_parameter'] or '').casefold() != 'version':
            from generic_windows_setup import resolve_version
            try:
                plan['source_version'] = resolve_version(source, '')
            except ValueError:
                pass
    return plan


def discover_rust(source, selected_recipe=None):
    """Select a declared dynamic source script for one unambiguous Rust EXE.

    A script cannot silently select a different workspace target. Explicit
    archive/bundler recipes stay with their native adapters.
    """
    from rust_windows_adapter import inspect
    from rust_special_adapter import detect
    from packpilot_core.services.powershell_script_inspector import (
        discover_build_scripts, inspect_powershell_parameters,
        declared_version_parameter_from_info, supports_skip_installer,
        parameter_names, find_parameter,
    )
    if detect(source):
        return None
    scripts = discover_build_scripts(source)
    if not scripts:
        return None
    rows, lock, cfg = inspect(source)
    if len(rows) != 1 or rows[0]['artifact'] != 'exe' or selected_recipe not in (None, '', rows[0]['recipe']):
        return None
    if len(scripts) != 1:
        raise ValueError('Rust uygulaması için birden fazla Windows derleme betiği bulundu.')
    script = scripts[0]
    from rust_windows_adapter import cargo_source_inputs, safe
    from path_safety import reject_reparse_path
    reject_reparse_path(lock)
    if not lock.is_file():
        raise ValueError('Rust derlemesi için Cargo.lock gerekli.')
    cargo_source_inputs(source, [safe(source, rows[0]['manifest']), lock.with_name('Cargo.toml')])
    if _path_has_link_component(script) or script.stat().st_size > 128 * 1024:
        raise ValueError('Rust Windows derleme betiği güvenli değil.')
    info = inspect_powershell_parameters(script.read_text(encoding='utf-8-sig'))
    version = declared_version_parameter_from_info(info)
    if not version:
        return None
    # Use only the explicit root payload contract, if present. A nested script
    # need not have a hard-coded Inno OutputDir/OutputBaseFilename.
    plan = None
    for filename, neutral in (('windows-build.json', True), ('packpilot-package.json', False)):
        path = source / filename
        if path.exists() or path.is_symlink():
            if _path_has_link_component(path) or not path.is_file() or path.stat().st_size > 128 * 1024:
                raise ValueError('Windows derleme tanımı güvenli değil.')
            plan = parse_contract(path.read_text(encoding='utf-8-sig'), neutral=neutral)
            if plan is not None:
                break
    if plan is None:
        plan = parse_contract('{}', neutral=True)
    update = find_parameter(info, 'UpdateRepository')
    plan.update(script=script, neutral=True, rust_native=True,
                version_parameter=version, script_parameters=parameter_names(info),
                script_parser=info['parser'], has_cmdlet_binding=bool(info.get('has_cmdlet_binding')),
                skip_installer_parameter=supports_skip_installer(info),
                update_repository_parameter=update['name'] if update and not update.get('is_switch') else None)
    return plan


def _snapshot_exe_paths(source):
    """Record pre-existing .exe files so stale artifacts are never mistaken for fresh build outputs."""
    import os
    excluded = {'.git', 'node_modules', 'target', 'venv', '.venv', '__pycache__', 'tests', 'test'}
    found = set()
    root = Path(source).resolve()
    for dirpath, dirnames, filenames in os.walk(root):
        current = Path(dirpath)
        dirnames[:] = [d for d in dirnames if d.casefold() not in excluded and not _path_has_link_component(current / d)]
        for fname in filenames:
            if fname.lower().endswith('.exe'):
                full = current / fname
                if full.is_file() and not _path_has_link_component(full):
                    found.add(full.resolve())
    return found


def _fresh_exe_candidates(source, preexisting):
    current = _snapshot_exe_paths(source)
    return sorted(p for p in (current - preexisting) if not _path_has_link_component(p) and p.stat().st_nlink == 1)


def build(source, plan, version, env, *, run, portable_only=False, update_repository=None):
    import shutil
    from build_receipt import verify_windows_pe

    powershell = shutil.which('powershell.exe')
    if not powershell:
        raise ValueError('Windows derlemesi için PowerShell gerekli.')
    if plan.get('rust_native'):
        script = Path(plan['script'])
        if (_path_has_link_component(script) or not script.is_file() or script.stat().st_nlink != 1
                or not script.resolve().is_relative_to(Path(source).resolve())):
            raise ValueError('Rust derleme betiği kaynak kökü içinde güvenli bir dosya olmalı.')
    dist = source / 'dist'
    if _path_has_link_component(dist) or (dist.exists() and not plan.get('rust_native')):
        raise ValueError('Windows betiği temiz bir dist klasörü üretmeli.')
    preexisting_exes = _snapshot_exe_paths(source)
    command = [powershell, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned',
               '-File', str(plan['script'])]
    version_param = str(plan.get('version_parameter') or '')
    version_method = 'source-fixed'
    if plan['neutral'] and version_param.casefold() in ('version', 'packpilottargetversion'):
        command.extend(('-' + version_param, version))
        version_method = '-' + version_param
    elif not plan['neutral']:
        env = {**env, 'PACKPILOT_TARGET_VERSION': version}
        version_method = 'env:PACKPILOT_TARGET_VERSION'
    elif not plan['source_version'] or version != plan['source_version']:
        raise ValueError('Bu proje sürüm değişikliğini desteklemiyor. Kaynak sürümü: '
                         + (plan['source_version'] or 'belirlenemedi'))
    skip_installer_used = False
    if portable_only and plan.get('skip_installer_parameter'):
        command.append('-' + plan['skip_installer_parameter'])
        skip_installer_used = True
    if plan.get('update_repository_parameter') and update_repository:
        from release_config_binding import target_fields
        fields = target_fields(update_repository)
        command.extend(('-' + plan['update_repository_parameter'], fields['repository']))
    try:
        script_rel = Path(plan['script']).resolve().relative_to(Path(source).resolve()).as_posix()
    except ValueError:
        script_rel = str(plan['script'])
    print('SOURCE_BUILD_SCRIPT_DETECTED=' + json.dumps({
        'script': script_rel,
        'parameters': plan.get('script_parameters', []),
        'parser': plan.get('script_parser', 'static-parser'),
        'has_cmdlet_binding': bool(plan.get('has_cmdlet_binding', False)),
        'version_parameter': plan.get('version_parameter'),
        'skip_installer_parameter': plan.get('skip_installer_parameter'),
        'update_repository_parameter': plan.get('update_repository_parameter'),
    }, ensure_ascii=False), flush=True)
    print('SOURCE_BUILD_SCRIPT_INVOCATION=' + json.dumps({
        'script': script_rel,
        'version_method': version_method,
        'target_version': version,
        'skip_installer_used': skip_installer_used,
        'update_repository_used': bool(plan.get('update_repository_parameter') and update_repository),
    }, ensure_ascii=False), flush=True)
    run(command, source, env=env, timeout=2400)
    fresh = _fresh_exe_candidates(source, preexisting_exes)
    setup_exes = [p for p in fresh if 'setup' in p.stem.casefold() or 'installer' in p.stem.casefold()]
    if (not _path_has_link_component(dist) and dist.is_dir() and
            (not plan.get('rust_native') or (any(p.parent == dist for p in fresh)
             and (portable_only or not setup_exes)))):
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
        if plan.get('rust_native') and portable_only and any(p.is_relative_to(dist) for p in setup_exes):
            raise ValueError('Rust Portable derlemesi Setup dosyasını ana uygulama olarak kullanamaz.')
        if plan.get('rust_native') and (exe.resolve() in preexisting_exes or exe.stat().st_nlink != 1):
            raise ValueError('Rust betiği önceden mevcut EXE üretemez.')
        verify_windows_pe(exe)
        if plan['neutral']:
            from source_postbuild_bridge import verify_setup_version_information
            verify_setup_version_information(exe, {'version': version}, app_executable=True)
        return exe, dist

    # Some source-owned Windows scripts (e.g. Rust/Tauri packaging scripts) produce
    # their fresh Setup EXE or portable EXE under a subdirectory such as <app>/release/
    # or <app>/dist/ rather than root dist/. Accept ONLY freshly created, PE-verified outputs.
    if not fresh:
        raise ValueError('Windows betiği dist klasörünü üretmedi.')
    app_exes = [p for p in fresh if p not in setup_exes]
    if not portable_only and len(setup_exes) == 1:
        if plan.get('rust_native'):
            # The installer version is not proof of the contained app version.
            if plan.get('executable'):
                app_exes = [p for p in app_exes if p.name.casefold() == plan['executable'].casefold()]
            if len(app_exes) != 1:
                raise ValueError('Rust Setup için doğrulanabilir tek yeni uygulama EXE gerekli.')
            from source_postbuild_bridge import verify_setup_version_information
            verify_windows_pe(app_exes[0])
            verify_setup_version_information(app_exes[0], {'version': version}, app_executable=True)
            plan['application_executable'] = app_exes[0]
        exe = setup_exes[0]
        verify_windows_pe(exe)
        if plan['neutral']:
            from source_postbuild_bridge import verify_setup_version_information
            verify_setup_version_information(exe, {'version': version}, app_executable=False)
        plan['script_produced_setup'] = True
        print('SOURCE_BUILD_SCRIPT_OUTPUT=' + json.dumps({
            'kind': 'setup',
            'artifact': exe.relative_to(Path(source).resolve()).as_posix(),
        }, ensure_ascii=False), flush=True)
        return exe, exe.parent
    if plan.get('rust_native') and portable_only and not app_exes:
        raise ValueError('Rust Portable derlemesi uygulama EXE üretmedi; Setup kabul edilmez.')
    chosen_pool = app_exes if (portable_only and app_exes) else fresh
    if plan.get('rust_native') and plan.get('executable'):
        chosen_pool = [p for p in chosen_pool if p.name.casefold() == plan['executable'].casefold()]
    if len(chosen_pool) != 1:
        raise ValueError('Windows betiği birden fazla yeni EXE üretti; kesin çıktı belirlenemedi.')
    exe = chosen_pool[0]
    if plan.get('rust_native') and portable_only and any(p.is_relative_to(exe.parent) for p in setup_exes):
        raise ValueError('Portable dağıtım klasörü Setup dosyası içeremez.')
    verify_windows_pe(exe)
    if plan['neutral']:
        from source_postbuild_bridge import verify_setup_version_information
        verify_setup_version_information(exe, {'version': version}, app_executable=True)
    plan['script_produced_setup'] = False
    print('SOURCE_BUILD_SCRIPT_OUTPUT=' + json.dumps({
        'kind': 'executable',
        'artifact': exe.relative_to(Path(source).resolve()).as_posix(),
    }, ensure_ascii=False), flush=True)
    return exe, exe.parent
