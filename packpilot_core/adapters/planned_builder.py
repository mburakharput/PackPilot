"""Multi-technology planned build and compiled/managed project test pipeline.

Extracted from generic_exe.py into packpilot_core.adapters so generic_exe.py
remains a clean orchestrator while preserving monkeypatch hooks on ``generic_exe``.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

from packpilot_core.modules.build_receipt import sha256
from local_source_prepare import _file_manifest
from path_safety import resolve_existing
from packpilot_core.services.source_archive_service import checked_file


def _ge():
    import generic_exe
    return generic_exe


def planned_build(args, work, source, env):
    from generic_build_plan import plan_candidate
    portable_exe_mode = getattr(args, 'delivery_mode', 'auto') == 'portable_exe'
    planned = plan_candidate(source, work, selected_recipe=getattr(args, "recipe", None),
                             portable_only=portable_exe_mode)
    kind = planned['output_kind']
    from rust_windows_adapter import SUPPORTED_KINDS as RUST_KINDS, ARCHIVES as RUST_ARCHIVES
    if not planned['issues'] and kind:
        _ge()._RECOVERY_PLAN.set({'engine': planned['engine'], 'output_kind': kind})
    if planned['issues'] or kind not in {
        'dotnet-publish-directory-candidate', 'cpp-build-directory-candidate',
        'go-build-directory-candidate', 'flutter-windows-directory-candidate',
        'python-briefcase-candidate', 'python-cxfreeze-candidate',
        'native-binary', 'windows-executable-candidate',
        'php-package-archive', 'ruby-bundle-archive',
        'otp-release-archive', 'lua-rock-archive',
        'game-export',
        'electron-installer-candidate', 'electron-app-image-candidate',
        'web-build-candidate', 'java-package-candidate',
        *RUST_KINDS,
    }:
        raise ValueError('Bu proje için desteklenen paket tarifi bulunamadı. ' + ' '.join(planned['issues']))
    # Fail closed before running the project's own tests or build scripts.
    # Only inspect executables actually used by the selected recipe.
    from generic_build_plan import check_plan_tools
    tool_status = check_plan_tools(planned)
    print('PROJECT_TOOL_CHECK=' + json.dumps(tool_status, ensure_ascii=False), flush=True)
    if not tool_status['ready']:
        missing = ', '.join(f"{item['tool']} (adım {item['stage']})" for item in tool_status['missing'])
        raise ValueError('Seçilen tarif için eksik derleme aracı: ' + (missing or str(tool_status['blocked_by'])))
    args.build_tools.extend(tool_status['found'])
    if planned['engine'] == 'Next.js + Electron':
        from next_electron_adapter import build
        return build(args,work,source,env,runner=_ge().run,cancelled=_ge()._CANCELLED.get())
    if args.window:
        raise ValueError('Konsol penceresi seçeneği yalnız Python projelerinde geçerli.')
    windows_payload = kind in {'dotnet-publish-directory-candidate', 'cpp-build-directory-candidate',
                               'go-build-directory-candidate', 'flutter-windows-directory-candidate',
                               'python-briefcase-candidate', 'python-cxfreeze-candidate',
                               'native-binary', 'windows-executable-candidate',
                               'rust-windows-payload-candidate'}
    launch_check = _ge().read_launch_check(source) if windows_payload else None
    java_recipe = None
    if kind == 'java-package-candidate':
        from java_windows_adapter import recipe
        java_recipe = recipe(source, args.package_format)
    if args.package_format == 'setup' and not windows_payload and kind not in {'electron-installer-candidate', 'java-package-candidate'}:
        raise ValueError('Bu tarif doğrudan Windows Setup teslim etmiyor. Otomatik veya Taşınabilir paket seçin.')
    from generic_windows_setup import choose_icon, create_installer, installer_compiler
    compiler = installer_compiler(args.package_format) if windows_payload else None
    if compiler:
        args.build_tools.append({'tool': 'Inno Setup', 'path': str(compiler)})
    if windows_payload and not compiler and args.package_format == 'auto':
        print('Inno Setup bulunamadı. EXE ve destek dosyaları ZIP olarak hazırlanıyor.', flush=True)
    if kind in RUST_KINDS:
        if kind in RUST_ARCHIVES and (getattr(args, 'delivery_identity', {}).get('approved_setup') or getattr(args, 'delivery_identity', {}).get('package_customization')):
            raise ValueError('Rust arşivlerine Windows Setup özelleştirmesi uygulanamaz.')
        if kind in RUST_ARCHIVES and getattr(args, 'compiled_test_contract_sha256', None):
            raise ValueError('Rust arşivi EXE davranış sözleşmesini çalıştıramaz.')
        from rust_windows_adapter import declared_version
        source_version = declared_version(source, planned['selected_recipe'])
        if source_version and source_version != args.version:
            raise ValueError('Rust geçici derleme sürümü hazırlanmadı veya hedef sürümden farklı; sürüm dönüşümünü yeniden doğrulayın.')
        from path_safety import reject_reparse_path
        cargo_target = work / 'cargo-target'
        reject_reparse_path(cargo_target, allow_missing=True)
        if cargo_target.exists():
            raise ValueError('Cargo derleme çıktı dizini önceden mevcut.')
        if planned.get('rust_special', {}).get('mode') in {'dioxus-web', 'leptos-ssr'} and (source / 'target').exists():
            raise ValueError('Rust web kaynak target dizini önceden mevcut.')
        if planned.get('rust_special') and (work / 'rust-special-output').exists():
            raise ValueError('Rust özel çıktı dizini önceden mevcut.')
        if kind in RUST_ARCHIVES and getattr(args, 'release_config_binding', None):
            raise ValueError('EXE yayın deposu bağlama sözleşmesi Rust arşivlerine uygulanamaz.')
        # Separate test outputs from release artifacts; Cargo CLI pins release target-dir.
        env = {**env, 'CARGO_TARGET_DIR': str(work / 'cargo-test-target')}
    hybrid = planned.get('rust_electron')
    hybrid_native = None
    if hybrid:
        from path_safety import reject_reparse_path
        target = work / 'cargo-target'
        reject_reparse_path(target, allow_missing=True)
        if target.exists() or hybrid['version'] != args.version or args.package_format == 'portable':
            raise ValueError('Rust + Electron için taze hedef, eşleşen sürüm ve Setup/otomatik format gerekli.')
        # Never use the unverified upstream installer fallback for a hybrid.
        if not installer_compiler('setup'):
            raise ValueError('Rust + Electron için ortak Inno Setup gerekli.')
        env = {**env, 'CARGO_TARGET_DIR': str(work / 'cargo-test-target')}
    if kind in RUST_KINDS and planned.get('rust_tauri'):
        from portable_exe_support import check_webview2_runtime
        wv2 = check_webview2_runtime()
        args.webview2_status = wv2
        print('WEBVIEW2_RUNTIME_STATUS=' + json.dumps(wv2, ensure_ascii=False), flush=True)
        print('WebView2 denetimi: ' + wv2['message'], flush=True)
    print(f"[5] Release derlemesi gerçekleştiriliyor · {planned['engine']}" if portable_exe_mode
          else f"[4] Paket oluşturuluyor · {planned['engine']}", flush=True)
    from packaging_contract import emit_progress
    emit_progress('technology-build')
    resolved_commands = {item['tool']: item['path'] for item in tool_status['found']}
    if planned['engine'] == 'JDK':
        (work / 'java-classes').mkdir()
        (source / 'target').mkdir()
    from generic_job_evidence import ACTIVE
    source_tests_pending = ACTIVE.get() is not None or bool(getattr(args, 'rust_version_transform', {}).get('files'))
    frontend_path = None
    if kind in RUST_KINDS and planned.get('rust_tauri') and planned.get('rust_frontend'):
        from path_safety import reject_reparse_path
        frontend_path = source / planned['rust_frontend']
        reject_reparse_path(frontend_path, allow_missing=True)
        if any(cmd[0] == 'npm.cmd' for cmd in planned['steps']) and frontend_path.exists():
            raise ValueError('Tauri frontend çıktı dizini derleme öncesinde mevcut; taze çıktı gerekli.')
    for step_index, command in enumerate(planned['steps'], start=1):
        _ge().check_cancel(args)
        dependency_step = len(command) > 1 and command[1] == 'ci' and Path(command[0]).stem.lower() == 'npm'
        rust_frontend_step = kind in RUST_KINDS and planned.get('rust_tauri') and command[0] == 'npm.cmd'
        if source_tests_pending and not dependency_step and not rust_frontend_step:
            _managed_prebuild_tests(args, source, env, resolved_commands)
            source_tests_pending = False
        if frontend_path is not None and command[:2] in (['cargo', 'build'], ['cargo', 'tauri']):
            from candidate_validation import _files_in
            from path_safety import reject_reparse_path
            reject_reparse_path(frontend_path)
            if not frontend_path.is_dir() or not any(p.stat().st_size for p in _files_in(frontend_path)):
                raise ValueError('Tauri frontend çıktı klasörü boş veya eksik.')
        if kind == 'dotnet-publish-directory-candidate' and command[:2] == ['dotnet','publish']:
            from native_metadata import dotnet_resource_switches
            command=[*command,*dotnet_resource_switches(args.delivery_identity,choose_icon(source,args.icon))]
        if command[0] == 'npx.cmd' and '--no-install' not in command:
            command = [command[0], '--no-install', *command[1:]]
        command = [resolved_commands.get(command[0], command[0]), *command[1:]]
        step_env = env
        if planned.get('rust_special') and not dependency_step:
            step_env = {**env, 'CARGO_TARGET_DIR': str(work / 'cargo-target')}
        _ge().run(command, source, env=step_env)
        if hybrid and planned['steps'][step_index-1][:2] == ['cargo', 'build']:
            from rust_electron_adapter import stage
            hybrid_native = stage(source, work, hybrid)
        # A command's successful exit is observable work; its internal
        # completion is unknown unless its own adapter supplies counters.
        emit_progress('recipe-command-' + str(step_index), 1, 1, 'steps',
                      work_offset=(step_index - 1) * .78 / len(planned['steps']),
                      work_share=.78 / len(planned['steps']))
    if kind in RUST_KINDS:
        from rust_windows_adapter import stage_payload
        stage_payload(source, work, planned)
        if planned.get('rust_tauri'):
            from source_postbuild_bridge import verify_setup_version_information
            special = planned.get('rust_special')
            if special:
                # Verify the app, not only the bundled installer basename.
                target = work / 'cargo-target'
                name = special['exe_name'] + '.exe'
                matches = [p for base in (target, *(d for d in target.iterdir() if d.is_dir()))
                           if (p := base / 'release' / name).is_file()]
                if len(matches) != 1:
                    raise ValueError('Tauri paketinde doğrulanabilir tek uygulama EXE gerekli.')
                from path_safety import reject_reparse_path
                reject_reparse_path(matches[0])
                verify_setup_version_information(matches[0], {'version': args.version}, app_executable=True)
                for installer in (work / 'rust-payload').glob('*.exe'):
                    verify_setup_version_information(installer, {'version': args.version}, app_executable=False)
            else:
                executable = work / 'rust-payload' / (planned['rust_target']['name'] + '.exe')
                verify_setup_version_information(executable, {'version': args.version}, app_executable=True)
    candidates = {
        **{rust_kind: [work / 'rust-payload'] for rust_kind in RUST_KINDS},
        'dotnet-publish-directory-candidate': [work / 'publish'],
        'cpp-build-directory-candidate': [work / 'cmake-build' / 'Release', work / 'meson-build', work / 'msbuild-release', work / 'qmake-build'],
        'go-build-directory-candidate': [work / 'go-build', source / 'build' / 'bin'],
        'python-briefcase-candidate': [source / 'build'],
        'python-cxfreeze-candidate': [source / 'build'],
        'native-binary': [source / 'zig-out' / 'bin', source / 'dist-newstyle', source / 'build', source],
        'windows-executable-candidate': [source / 'bin', source / 'Release', source],
        'php-package-archive': [source],
        'ruby-bundle-archive': [source],
        'otp-release-archive': [source / '_build' / 'prod' / 'rel', source / '_build'],
        'lua-rock-archive': [source],
        'game-export': [work / 'game-export'],
        'flutter-windows-directory-candidate': [
            source / 'build' / 'windows' / 'x64' / 'runner' / 'Release',
            source / 'build' / 'windows' / 'runner' / 'Release',
        ],
        'electron-installer-candidate': [source / 'dist', source / 'out' / 'make'],
        'electron-app-image-candidate': [source / 'dist', source / 'out'],
        'web-build-candidate': [source / 'out', source / 'dist', source / 'build', source / '.next'],
        'java-package-candidate': [source / 'target', source / 'build' / 'libs'],
    }[kind]
    available = [p for p in candidates if p.is_dir()]
    web_config = next((source / name for name in ('packpilot-package.json', 'pilotage-package.json')
                       if (source / name).is_file()), None) if kind == 'web-build-candidate' else None
    if web_config is not None:
        declared = json.loads(web_config.read_text(encoding='utf-8-sig')).get('web_output')
        if declared is not None:
            if declared not in {'out', 'dist', 'build', '.next'}:
                raise ValueError('web_output yalnız out/dist/build/.next olabilir.')
            available = [p for p in available if p == source / declared]
    if len(available) != 1:
        raise ValueError('Tek bir paket çıktı klasörü doğrulanamadı.')
    folder = available[0]
    if not resolve_existing(folder).is_relative_to(work) or folder.is_junction() or folder.is_symlink():
        raise ValueError('Paket çıktı klasörü güvenli değil.')
    _ge().verified_build_work('recipe-output-found', .78, .07, 'Tek ve güvenli proje çıktısı doğrulandı')
    if kind in {'dotnet-publish-directory-candidate', 'rust-windows-payload-candidate'}:
        from release_config_binding import copy_payload
        copy_payload(args, source, folder)
    if hybrid:
        from rust_electron_adapter import verify_packaged
        if hybrid_native is None:
            raise ValueError('Rust + Electron yerel çıktı kayıp.')
        print('RUST_ELECTRON_PAYLOAD=' + json.dumps(verify_packaged(source, hybrid_native)), flush=True)
    if kind == 'electron-installer-candidate' and args.package_format != 'portable':
        from electron_windows_adapter import standard_setup
        def validate_electron(executable):
            launch = _ge().read_launch_check(source)
            if launch is not None:
                _ge().verify_exe_launch(executable, work, env, launch)
                args.runtime_smoke_passed = True
                args.runtime_payload_evidence['launch_tested'] = True
            run_compiled_tests(args, source, executable, work, env)
        standard = standard_setup(args, work, source, cancelled=_ge()._CANCELLED.get(),
                                  application_validator=validate_electron)
        if standard is not None:
            return standard
        if hybrid:
            raise ValueError('Rust + Electron ortak Setup üretilemedi; doğrulanmamış kurulum kullanılmaz.')
    # A Next.js standalone server needs static/public files alongside server.js.
    # Do not mistake a raw .next directory for a deployable standalone bundle.
    if kind == 'web-build-candidate' and folder.name == '.next' and (folder / 'standalone').is_dir():
        from runtime_payload_adapters import prepare_nextjs_standalone
        folder = prepare_nextjs_standalone(source, folder, work / 'nextjs-standalone-payload')
        print('NEXTJS_STANDALONE_RESOURCES_STAGED=public and .next/static', flush=True)
    # One shared, fail-closed integrity gate for the supported build adapters.
    if kind == 'electron-app-image-candidate':
        from electron_windows_adapter import portable_payload
        def validate_portable_electron(executable):
            launch = _ge().read_launch_check(source)
            if launch is not None:
                _ge().verify_exe_launch(executable, work, env, launch)
                args.runtime_smoke_passed = True
                args.runtime_payload_evidence['launch_tested'] = True
            run_compiled_tests(args, source, executable, work, env)
        app_folder, executable = portable_payload(args, work, source, application_validator=validate_portable_electron)
        args.portable_payload_dir = app_folder
        return executable
    if kind in ('electron-installer-candidate', 'dotnet-publish-directory-candidate',
                'web-build-candidate', 'cpp-build-directory-candidate', 'go-build-directory-candidate',
                'python-briefcase-candidate', 'python-cxfreeze-candidate',
                'native-binary', 'windows-executable-candidate',
                'php-package-archive', 'ruby-bundle-archive',
                'otp-release-archive', 'lua-rock-archive',
                'game-export',
                'flutter-windows-directory-candidate', 'java-package-candidate', *RUST_KINDS):
        from candidate_validation import verify_candidate
        adapter = ('electron' if kind == 'electron-installer-candidate' else
                   'dotnet' if kind == 'dotnet-publish-directory-candidate' else
                   'rust' if kind in RUST_KINDS else
                   'cpp' if kind == 'cpp-build-directory-candidate' else
                   'go' if kind == 'go-build-directory-candidate' else
                   'python' if kind in {'python-briefcase-candidate', 'python-cxfreeze-candidate'} else
                   'flutter' if kind == 'flutter-windows-directory-candidate' else
                   'java' if kind == 'java-package-candidate' else
                   planned['technology'] if kind in {
                       'native-binary', 'windows-executable-candidate',
                       'php-package-archive', 'ruby-bundle-archive',
                       'otp-release-archive', 'lua-rock-archive',
                       'game-export',
                   } else
                   'nextjs' if (folder.name == '.next' or folder.name == 'nextjs-standalone-payload') else 'node')
        evidence = verify_candidate(folder, adapter, output_kind=kind)
        from runtime_payload_adapters import verify_runtime_payload
        runtime_evidence = (verify_runtime_payload(folder, adapter, source=source)
                            if adapter not in {'cpp', 'go', 'flutter', 'java', 'rust'} else
                            {'status': 'integrity-only', 'runtime_verified': False, 'technology': adapter})
        args.runtime_payload_evidence = runtime_evidence
        print('RUNTIME_PAYLOAD_VERIFIED=' + json.dumps(runtime_evidence, ensure_ascii=False), flush=True)
        print('CANDIDATE_INTEGRITY_VERIFIED=' + json.dumps({
            'technology': adapter, 'file_count': evidence['file_count'],
            'inventory_sha256': evidence['inventory_sha256'],
            'release_eligible': False}, ensure_ascii=False), flush=True)
        _ge().verified_build_work('recipe-output-verified', .85, .10, 'Paket çıktısının bütünlüğü doğrulandı')
    if kind == 'electron-installer-candidate':
        if args.package_format == 'portable':
            raise ValueError('Bu Electron tarifi kurulum paketi üretir. Otomatik veya Windows kurulum dosyası seçin.')
        from electron_windows_adapter import standard_setup
        standard = standard_setup(args, work, source, cancelled=_ge()._CANCELLED.get())
        if standard is not None:
            return standard
        if getattr(args, 'release_config_binding', None):
            raise ValueError('Yayın yapılandırması için doğrulanabilir Electron unpacked çıktı ve Inno Setup gerekli.')
        print('ADAPTER_LIMITATION=Mevcut Electron kurulum tarifi; ortak Inno deneyimi doğrulanmadı.', flush=True)
        from project_technology_label import electron_packager
        print('PACKAGING_TECHNOLOGY='+json.dumps({'label':'Electron','packager':electron_packager(source)},ensure_ascii=False),flush=True)
        exes = sorted(p for p in folder.rglob('*.exe')
                      if not any(part.endswith('-unpacked') for part in p.relative_to(folder).parts))
        if len(exes) != 1:
            raise ValueError('Tek bir Electron kurulum EXE dosyası belirlenemedi.')
        return checked_file(folder, exes[0].relative_to(folder))
    files, _ = _file_manifest(folder)
    if kind in RUST_ARCHIVES:
        if kind == 'rust-library-archive-candidate':
            from packaging_contract import pe_architecture
            args.delivery_identity['architecture'] = pe_architecture(folder / (planned['rust_target']['name'] + '.dll'))
        else:
            args.delivery_identity['architecture'] = None
    if kind in {'dotnet-publish-directory-candidate', 'cpp-build-directory-candidate',
                'go-build-directory-candidate', 'flutter-windows-directory-candidate',
                'python-briefcase-candidate', 'python-cxfreeze-candidate',
                'native-binary', 'windows-executable-candidate',
                'rust-windows-payload-candidate'}:
        executables = [folder / name for name in files if name.lower().endswith('.exe')]
        if not executables:
            raise ValueError('Derleme çıktısında Windows EXE bulunamadı.')
        for exe in executables:
            _ge().verify_windows_pe(exe)
        from packaging_contract import pe_architecture
        architectures = {pe_architecture(exe) for exe in executables}
        if len(architectures) != 1:
            raise ValueError('Paket çıktısında karışık Windows mimarileri bulundu.')
        if hasattr(args, 'delivery_identity'):
            args.delivery_identity['architecture'] = architectures.pop()
        if compiler or launch_check is not None or getattr(args, 'delivery_identity', None):
            root_exes = [exe for exe in executables if exe.parent == folder]
            if len(root_exes) != 1:
                raise ValueError('Açılış veya kurulum için çıktı kökünde tek bir uygulama EXE’si gerekli.')
            executable = root_exes[0]
        if getattr(args, 'compiled_test_contract_sha256', None) and not (compiler or launch_check is not None):
            root_exes = [exe for exe in executables if exe.parent == folder]
            if len(root_exes) != 1:
                raise ValueError('Davranış testi için tek ana EXE gerekli.')
            executable = root_exes[0]
        if kind == 'rust-windows-payload-candidate' and not planned.get('rust_tauri') and getattr(args, 'rust_version_transform', {}).get('files'):
            from rust_release_version import verify_existing_exe_version
            verify_existing_exe_version(executable, args.version)
        if getattr(args, 'delivery_identity', None):
            if kind == 'dotnet-publish-directory-candidate':
                from packaging_contract import verify_pe_metadata
                from native_metadata import icon_matches
                args.application_metadata=verify_pe_metadata(executable,args.delivery_identity)
                if not icon_matches(executable,choose_icon(source,args.icon)):
                    raise ValueError('.NET derleyicisi seçilen simgeyi gömmedi; proje ApplicationIcon tarifini kontrol edin.')
                args.application_metadata['selected_icon_verified']=True
            else:
                from native_metadata import ensure_generated_identity
                args.application_metadata = ensure_generated_identity(executable, args.delivery_identity,
                                                                      choose_icon(source,args.icon), work_root=work)
            if kind == 'rust-windows-payload-candidate' and (planned.get('rust_tauri') or getattr(args, 'rust_version_transform', {}).get('files')):
                from source_postbuild_bridge import verify_setup_version_information
                verify_setup_version_information(executable, {'version': args.version}, app_executable=True)
            files, _ = _file_manifest(folder)
        if launch_check is not None:
            _ge().check_cancel(args)
            _ge().verify_exe_launch(executable, work, env, launch_check)
            _ge().check_cancel(args)
            if _file_manifest(folder)[0] != files:
                raise ValueError('Açılış kontrolü sırasında derleme çıktısı değişti.')
            args.runtime_smoke_passed = True
            print('WINDOWS_RUNTIME_SMOKE_VERIFIED=EXE açılış kontrolü geçti.', flush=True)
        if getattr(args, 'compiled_test_contract_sha256', None):
            run_compiled_tests(args, source, executable, work, env)
        if compiler:
            _ge().check_cancel(args)
            return create_installer(work, executable, folder, args.name, args.version,
                                    args.publisher, choose_icon(source, args.icon), compiler,
                                            metadata=getattr(args, 'delivery_identity', None), cancelled=_ge()._CANCELLED.get())
        if portable_exe_mode:
            args.portable_payload_dir = folder
            return executable
    elif kind == 'java-package-candidate':
        if java_recipe is not None:
            from java_windows_adapter import build_image
            folder, executable = build_image(java_recipe, args, work, source, folder, runner=_ge().run)
            files, _ = _file_manifest(folder)
            launch = _ge().read_launch_check(source)
            if launch is not None:
                _ge().verify_exe_launch(executable, work, env, launch)
                args.runtime_smoke_passed = True
            run_compiled_tests(args, source, executable, work, env)
            java_compiler = installer_compiler(args.package_format)
            if java_compiler:
                return create_installer(work, executable, folder, args.name, args.version,
                                        args.publisher, choose_icon(source, args.icon), java_compiler,
                                        metadata=args.delivery_identity, cancelled=_ge()._CANCELLED.get())
            if portable_exe_mode:
                args.portable_payload_dir = folder
                return executable
        else:
            files = {name: data for name, data in files.items() if name.lower().endswith(('.jar', '.war'))}
    if not files:
        raise ValueError('Paket çıktı klasörü boş.')
    target = work / (args.name + '.zip')
    print('PACKAGING_TECHNOLOGY='+json.dumps({'label':getattr(args,'delivery_identity',{}).get('source_technology',adapter),'packager':'ZIP'},ensure_ascii=False),flush=True)
    with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(files):
            archive.write(folder / name, name)
    return target


def run_compiled_tests(args, source, executable, work, env):
    expected = getattr(args, 'compiled_test_contract_sha256', None)
    if expected is None:
        return None
    from executable_tests import run_contract
    evidence = run_contract(source, executable, work, env, cancelled=_ge()._CANCELLED.get(),
                            expected_contract_sha256=expected)
    if evidence is None:
        raise ValueError('Kaynakta tanımlanan davranış testi sözleşmesi kayboldu.')
    args.compiled_test_evidence = evidence
    from generic_job_evidence import compiled_passed
    compiled_passed(evidence)
    args.project_test_plan = [{'mode': evidence['mode'], 'case_count': evidence['case_count'],
                              'contract_sha256': evidence['contract_sha256']}]
    runtime = getattr(args, 'runtime_payload_evidence', None)
    if isinstance(runtime, dict):
        runtime.update(launch_tested=True, compiled_behavior_tests_passed=True)
    print('COMPILED_BEHAVIOR_TESTS_VERIFIED=' + json.dumps(evidence, ensure_ascii=True), flush=True)
    return evidence


def allows_compiled_test_gate(source):
    from executable_tests import has_conventional_tests, read_contract
    return not has_conventional_tests(source) and read_contract(source) is not None


def completed_project_checks(args, source, env):
    expected = getattr(args, 'compiled_test_contract_sha256', None)
    if expected is None and getattr(args, '_preverified_source_tests', False):
        print('PROJECT_TESTS_REUSED=Geçerli Test Merkezi kanıtı kullanıldı.', flush=True)
        return True
    preverified = getattr(args, 'preverified_project_recipe', None)
    if preverified is not None and expected is None:
        from test_recipes import describe
        if describe(source, 'generic-project', '') != preverified:
            raise ValueError('Doğrulanmış proje test tarifi değişti.')
        return True
    if expected is None:
        return planned_project_checks(source, env)
    evidence = getattr(args, 'compiled_test_evidence', None)
    if (not evidence or not evidence.get('passed') or evidence.get('contract_sha256') != expected
            or sha256(source / 'pilotage-executable-tests.json') != expected):
        raise ValueError('Tanımlı çalıştırılabilir davranış testleri doğrulanmadı.')
    from executable_tests import has_conventional_tests
    if has_conventional_tests(source) and planned_project_checks(source, env) is not True:
        return False
    if sha256(source / 'pilotage-executable-tests.json') != expected:
        raise ValueError('Proje testleri sırasında EXE davranış sözleşmesi değişti.')
    print('PROJECT_TESTS_PASSED=Açık EXE davranış sözleşmesi geçti; mevcut proje testleri korundu.', flush=True)
    return True


def _managed_prebuild_tests(args, source, env, resolved_commands):
    """Run existing source test recipes before the application's final build."""
    from executable_tests import read_contract, has_conventional_tests
    if getattr(args, '_preverified_source_tests', False):
        print('PROJECT_TESTS_REUSED=Proje testleri Test Merkezi kanıtından kullanıldı.', flush=True)
        return
    if read_contract(source) is not None and not has_conventional_tests(source):
        return  # Binary behavior checks are necessarily deferred until compilation.
    from test_recipes import describe, NoTestRecipe
    from profile_test_cli import execute
    from process_tree import run_owned_command
    from generic_job_evidence import profile_passed
    try:
        recipe = describe(source, 'generic-project', '')
    except NoTestRecipe:
        return
    def runner(command, **options):
        from shared_test_execution import run_project_test
        resolved = [resolved_commands.get(command[0], command[0]), *command[1:]]
        return run_project_test(
            resolved, source=options['cwd'], base_env=env,
            child_env=options.get('env'), timeout=None,
            cancelled=_ge()._CANCELLED.get(), selected_python=env.get('PILOTAGE_BUILD_PYTHON'),
            on_line=options.get('on_line'))
    runner._packpilot_real_runner = True
    print('PROJECT_TESTS_STARTED=managed-prebuild', flush=True)
    result = execute('generic-project', source, '', source_analysis=False, runner=runner)
    profile_passed(result)
    if result.get('non_exact_dependencies'):
        raise RuntimeError('Deneysel test bağımlılıklarıyla alınan sonuç normal derleme/yayın izni vermez; '
                           'orijinal bağımlılık doğrulaması veya ayrı açık kabul gerekli.')
    print('PROJECT_TESTS_PASSED=Yönetilen ön derleme testleri doğrulandı.', flush=True)
    args.preverified_project_recipe = recipe
    args.project_test_plan = [{'mode': result['mode'], 'command_count': result['command_count'],
                               'fingerprints': result['fingerprints']}]


def planned_project_checks(source, env, *, work=None):
    from profile_test_cli import execute
    from process_tree import run_owned_command
    from test_recipes import NoTestRecipe
    from project_test_timeout import test_timeout_seconds
    deadline = test_timeout_seconds(env)
    print(f'PROJECT_TEST_TIMEOUT_LIMIT={deadline} saniye' if deadline is not None
          else 'PROJECT_TEST_TIMEOUT_LIMIT=Yok (iptal ve hata denetimi etkin)', flush=True)

    def runner(command, **options):
        audit = source / 'tools/run_audit_tests.py'
        from packpilot_core.adapters.self_source import has_packpilot_audit_runner
        self_suite = work is not None and has_packpilot_audit_runner(source)
        selected_python = env.get('PILOTAGE_BUILD_PYTHON')
        if os.path.normcase(command[0]) == os.path.normcase(sys.executable):
            if selected_python:
                command = [selected_python, *command[1:]]
            elif getattr(sys, 'frozen', False):
                command = [*_ge().builder_python(), *command[1:]]
        if self_suite and command[1:3] == ['-m', 'pytest']:
            pytest_args = [arg for arg in command[3:] if arg != '-q']
            if '--maxfail=1' not in pytest_args:
                pytest_args.append('--maxfail=1')
            command = [command[0], str(audit), *pytest_args, '-v', '--tb=short',
                       '-p', 'packaging_test_progress',
                       '--basetemp', str(work / 'project-test-temp'),
                       '-p', 'no:cacheprovider', '--pilotage-disposable-tests']
            from process_tree import run_owned_command_streaming
            child_env = options.get('env')
            execution_env = {**env, **(child_env if child_env is not None else {}),
                             'QT_QPA_PLATFORM': 'offscreen'}
            execution_env.pop('PILOTAGE_CONTROL_FILE', None)
            execution_env.pop('PILOTAGE_CONTROL_TOKEN', None)
            return run_owned_command_streaming(
                command, cwd=options['cwd'], check=options['check'],
                env=execution_env, timeout=deadline,
                cancelled=_ge()._CANCELLED.get(), on_line=lambda line: None)
        from shared_test_execution import run_project_test
        child_env = options.get('env')
        # Preserve the existing build/test failure policy, without inventing
        # another default deadline or swallowing the real child exit status.
        is_pytest = len(command) >= 3 and command[1:3] == ['-m', 'pytest']
        if is_pytest and '--maxfail=1' not in command:
            command = [*command, '--maxfail=1']
        return run_project_test(
            command, source=options['cwd'], base_env=env,
            child_env=child_env, timeout=deadline,
            cancelled=_ge()._CANCELLED.get(), selected_python=env.get('PILOTAGE_BUILD_PYTHON'),
            on_line=options.get('on_line'))

    runner._packpilot_real_runner = True
    try:
        print('PROJECT_TESTS_STARTED=project-recipe', flush=True)
        result = execute('generic-project', source, '', source_analysis=False, runner=runner)
        from generic_job_evidence import profile_passed
        profile_passed(result)
        if result.get('non_exact_dependencies'):
            print('PROJECT_TESTS_EXPERIMENTAL=Testler deneysel bağımlılıklarla tamamlandı; otomatik yayın engellendi.', flush=True)
            return False
    except NoTestRecipe:
        return None
    except subprocess.TimeoutExpired as exc:
        seconds = exc.timeout
        print(f'PROJECT_TESTS_TIMEOUT=Proje testleri {seconds} saniyede tamamlanamadı; '
              'testlerin başarısız olduğu kanıtlanmadı. Süre sınırını ayarlayın '
              'veya ayrıntılı test çıktısını inceleyin.', flush=True)
        print('PROJECT_TESTS_FAILED=Proje testleri zaman aşımına uğradı.', flush=True)
        return False
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f'PROJECT_TESTS_FAILED=Test tarifi: {exc}', flush=True)
        return False
    print('PROJECT_TESTS_PASSED=Proje davranış testleri geçti.', flush=True)
    return True
