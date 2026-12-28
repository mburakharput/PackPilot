"""Python, PyInstaller, startup-check, and extension build pipeline.

Extracted from generic_exe.py into packpilot_core.adapters so generic_exe.py
focuses on orchestration and CLI entrypoints while preserving full
monkeypatch compatibility via ``generic_exe``.
"""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

from packpilot_core.modules.build_receipt import sha256
from packpilot_core.services.source_archive_service import checked_file
from packpilot_core.adapters.python_contract_gen import generate_python_contract_test


def _ge():
    import generic_exe
    return generic_exe


def builder_python():
    """Select a real interpreter when the GUI itself is a frozen Windows EXE."""
    configured = os.environ.get('PILOTAGE_BUILD_PYTHON', '').strip()
    if configured:
        selected = Path(configured).expanduser()
        if not selected.is_file() or selected.suffix.lower() != '.exe':
            raise ValueError('PILOTAGE_BUILD_PYTHON geçerli bir Python yorumlayıcısını göstermeli.')
        return [str(selected)]
    if not getattr(sys, 'frozen', False):
        return [sys.executable]
    launcher = shutil.which('py')
    if launcher:
        return [launcher, '-3']
    interpreter = shutil.which('python')
    if interpreter:
        return [interpreter]
    raise ValueError('EXE olarak çalışan Paketleme Merkezi için Python 3 kurulu olmalı. Python yorumlayıcısını seçin veya PILOTAGE_BUILD_PYTHON ayarlayın.')


def preflight_packpilot_build(source, work, env, *, require_tests=False):
    from generic_windows_setup import installer_compiler
    from installed_dependencies import PROBE

    command = builder_python()
    try:
        check = 'import sys, PyInstaller; print(sys.executable)'
        if require_tests:
            check += '; import pytest, pytestqt'
        probe = _ge().run([*command, '-c', check],
                    work, env=env, capture_output=True, encoding='utf-8', timeout=20)
        interpreter = probe.stdout.strip()
        if not interpreter or not Path(interpreter).is_file():
            raise ValueError('Derleme Python’unun tam yolu belirlenemedi.')
        print('Derleme Python’u: ' + interpreter, flush=True)
        _ge().run([interpreter, '-c', PROBE, str(source / 'requirements.txt')], work, env=env, timeout=30)
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise ValueError('PackPilot derleme ön kontrolü başarısız. Gerekli Araçlar’da seçilen Python’a '
                         'requirements.txt bağımlılıklarını kurun. Python: ' + command[0]) from exc
    installer_compiler('setup')
    return interpreter


def read_launch_check(source):
    """Read the project's explicit, bounded EXE startup contract."""
    filename = 'pilotage-launch-check.json'
    if not (source / filename).exists():
        return None
    path = checked_file(source, filename)
    try:
        config = json.loads(path.read_text(encoding='utf-8-sig'))
    except (UnicodeError, ValueError) as exc:
        raise ValueError(f'{filename}: geçerli JSON gerekli.') from exc
    if not isinstance(config, dict) or config.keys() - {'args', 'timeout_seconds', 'expected_exit_code'}:
        raise ValueError(f'{filename}: desteklenmeyen alan.')
    arguments = config.get('args')
    timeout = config.get('timeout_seconds', 30)
    expected = config.get('expected_exit_code', 0)
    if (not isinstance(arguments, list) or len(arguments) > 32
            or any(not isinstance(arg, str) or len(arg) > 1024 or '\x00' in arg for arg in arguments)
            or type(timeout) is not int or not 1 <= timeout <= 90
            or type(expected) is not int or not 0 <= expected <= 255):
        raise ValueError(f'{filename}: args, timeout_seconds veya expected_exit_code geçersiz.')
    return arguments, timeout, expected


def verify_exe_launch(executable, work, env, recipe):
    arguments, timeout, expected = recipe
    env = {key: value for key, value in env.items()
           if key.upper() not in {'PYTHONPATH', 'PYTHONHOME'}}
    print('EXE açılış kontrolü çalıştırılıyor.', flush=True)
    try:
        from process_tree import run_owned_command
        result = run_owned_command([str(executable), *arguments], cwd=work, env=env, timeout=timeout,
                                   stdin=subprocess.DEVNULL, check=False)
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f'EXE açılış kontrolü {timeout} saniyede tamamlanmadı.') from exc
    if result.returncode != expected:
        raise ValueError(f'EXE açılış kontrolü başarısız. Beklenen çıkış kodu {expected}, alınan {result.returncode}.')


def python_startup_checks(python_cmd, source, entry, work, env):
    """Derive startup checks from direct imports in the entry and local modules."""
    import ast

    pending = [entry]
    visited = set()
    required = set()
    dynamic = set()
    unresolved = []

    def constant_string(node, bindings):
        match node:
            case ast.Constant(value=str(value)):
                return value
            case ast.Name(id=name):
                return bindings.get(name)
            case ast.BinOp(left=left, op=ast.Add(), right=right):
                prefix = constant_string(left, bindings)
                suffix = constant_string(right, bindings)
                if prefix is not None and suffix is not None:
                    return prefix + suffix
        return None

    while pending:
        path = pending.pop()
        if path in visited:
            continue
        visited.add(path)
        try:
            code = path.read_bytes()
            compile(code, str(path), 'exec')
            syntax = ast.parse(code, filename=str(path))
        except SyntaxError as exc:
            raise ValueError(f'{path.relative_to(source)}:{exc.lineno}: Python sözdizimi hatası: {exc.msg}') from exc
        importlib_available = False
        bindings = {}
        for node in syntax.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    bindings.pop(alias.asname or alias.name.split('.')[0], None)
                imports = [alias.name for alias in node.names]
                importlib_available |= any(alias.name == 'importlib' and alias.asname is None
                                           for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                for alias in node.names:
                    bindings.pop(alias.asname or alias.name, None)
                imports = [node.module]
            else:
                value = node.value if isinstance(node, (ast.Expr, ast.Assign, ast.AnnAssign)) else None
                module = None
                match value:
                    case ast.Call(func=ast.Attribute(value=ast.Name(id='importlib'), attr='import_module'),
                                  args=[argument], keywords=[]) if importlib_available:
                        module = constant_string(argument, bindings)
                        if module is None or not all(part.isidentifier() for part in module.split('.')):
                            unresolved.append(f'{path.relative_to(source).as_posix()}:{node.lineno}')
                            module = None
                if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                    name = node.targets[0].id
                    constant = constant_string(value, bindings)
                    if constant is None:
                        bindings.pop(name, None)
                    else:
                        bindings[name] = constant
                    if name == 'importlib':
                        importlib_available = False
                elif not isinstance(node, (ast.Expr, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    bindings.clear()
                if module is None:
                    continue
                dynamic.add(module)
                imports = [module]
            for name in imports:
                root = name.split('.')[0]
                required.add(root)
                for directory in dict.fromkeys((entry.parent, source)):
                    local = next((candidate for candidate in (
                        directory / (root + '.py'), directory / root / '__init__.py',
                    ) if candidate.is_file() and not candidate.is_symlink()), None)
                    if local is not None:
                        pending.append(local)
                        break

    qt_bindings = sorted(required.intersection({'PySide6', 'PyQt6', 'PyQt5'}))
    checks = {'direct_imports': sorted(required), 'dynamic_imports': sorted(dynamic),
              'unresolved_dynamic_imports': unresolved, 'qt_window_probe': bool(qt_bindings)}
    print('PYTHON_STARTUP_CHECK_PLAN=' + json.dumps(checks, ensure_ascii=False), flush=True)
    if required:
        probe = work / 'pilotage_startup_probe.py'
        binding = qt_bindings[0] if qt_bindings else ''
        if len(qt_bindings) > 1:
            raise ValueError('Başlangıç kodunda birden fazla Qt kitaplığı bulundu: ' + ', '.join(qt_bindings))
        probe.write_text(
            'import importlib.util\n'
            f'missing = [name for name in {sorted(required)!r} if importlib.util.find_spec(name) is None]\n'
            'if missing:\n'
            '    raise SystemExit("Eksik başlangıç modülleri: " + ", ".join(missing))\n'
            + (f'from {binding}.QtWidgets import QApplication, QWidget\n'
               'app = QApplication([])\n'
               'window = QWidget()\n'
               'window.show()\n'
               'app.processEvents()\n'
               'if not window.isVisible():\n'
               '    raise SystemExit("Qt pencere kontrolü başarısız.")\n'
               'window.close()\n' if binding else ''),
            encoding='utf-8',
        )
        probe_env = {**env, 'PYTHONPATH': os.pathsep.join(
            value for value in (str(entry.parent), env.get('PYTHONPATH')) if value)}
        if checks['qt_window_probe']:
            probe_env['QT_QPA_PLATFORM'] = 'offscreen'
        try:
            _ge().run([*python_cmd, str(probe)], source, env=probe_env, timeout=30)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError('Python başlangıç kontrolü başarısız. Eksik modül veya Qt hatası için işlem günlüğünü inceleyin.') from exc
    print('PYTHON_STARTUP_CHECKS_PASSED=', flush=True)
    return checks


def python_build(args, work, source, entry, *, payload_only=False, spec=None):
    print('PACKAGING_TECHNOLOGY='+json.dumps({'label':getattr(args,'delivery_identity',{}).get('source_technology','Python'),'packager':'PyInstaller'},ensure_ascii=False),flush=True)
    from importlib.metadata import PackageNotFoundError, version
    from importlib.util import find_spec

    launch_check = read_launch_check(source)
    python_cmd = builder_python()
    python_tool = {'tool': 'Python', 'path': python_cmd[0], 'arguments': python_cmd[1:]}
    pyinstaller_tool = {'tool': 'PyInstaller', 'invocation': [*python_cmd, '-m', 'PyInstaller']}
    if getattr(sys, 'frozen', False) or python_cmd != [sys.executable]:
        try:
            result = subprocess.run([*python_cmd, '-m', 'PyInstaller', '--version'],
                                    cwd=work, check=True, capture_output=True, timeout=20)
            pyinstaller_tool['version'] = result.stdout.decode('utf-8', errors='replace').strip()
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise ValueError('Derleme için seçilen Python ortamında PyInstaller kurulu değil.') from exc
    elif find_spec('PyInstaller') is None:
        raise ValueError('Python EXE üretmek için PyInstaller gerekli. Uygulamayı açtığınız Python ile python -m pip install pyinstaller komutunu çalıştırın.')
    else:
        python_tool['version'] = '.'.join(map(str, sys.version_info[:3]))
        try:
            pyinstaller_tool['version'] = version('PyInstaller')
        except PackageNotFoundError:
            pass
    if hasattr(args, 'build_tools'):
        args.build_tools.extend((python_tool, pyinstaller_tool))
    from packaging_contract import emit_progress
    emit_progress('technology-build')
    _ge().verified_build_work('python-build-tools-verified', 0., .05, 'Python ve PyInstaller doğrulandı')
    print('Python başlangıç dosyası: ' + str(entry.relative_to(source)), flush=True)
    from packpilot_core.adapters.self_source import is_packpilot_runtime_source, python_source_paths
    is_pilotage = is_packpilot_runtime_source(source)
    source_paths = python_source_paths(source) if is_pilotage else (source,)
    env = {**os.environ, 'PYTHONPATH': os.pathsep.join(map(str, source_paths))}
    dependencies = work / 'dependencies'
    requirements = source / 'requirements.txt'
    use_installed = getattr(args, 'use_installed_dependencies', False)
    if requirements.is_file() and use_installed:
        from installed_dependencies import PROBE
        _ge().run([*python_cmd, '-c', PROBE, str(requirements)], source, env=env, timeout=30)
    elif requirements.is_file():
        _ge().run([*python_cmd, '-m', 'pip', 'install', '--target', str(dependencies),
             '-r', str(requirements)], source, env=env)
        env['PYTHONPATH'] += os.pathsep + str(dependencies)
    args.python_startup_checks = python_startup_checks(python_cmd, source, entry, work, env)
    _ge().verified_build_work('python-startup-verified', .05, .10, 'Python başlangıç kontrolleri geçti')
    _ge().check_cancel(args)
    # Keep build-time startup, inferred behavior and EXE checks; avoid repeating
    # pytest already passed for the identical source and test environment.
    tested = None if payload_only else _ge().python_project_checks(
        python_cmd, source, entry, env, work, args,
        include_pytest=not getattr(args, '_preverified_source_tests', False))
    if tested is False:
        raise ValueError('Proje testleri başarısız; kurulum üretimi ve teslim engellendi.')
    if tested is None and getattr(args, '_preverified_source_tests', False):
        # No duplicate pytest command was launched; the verified source-test
        # receipt is still the evidence for the project's Test stage.
        tested = True
    portable_exe_mode = getattr(args, 'delivery_mode', 'auto') == 'portable_exe'
    print('[5] Release derlemesi gerçekleştiriliyor.' if portable_exe_mode else '[4] Windows EXE oluşturuluyor', flush=True)
    dist = work / 'dist'
    # PackPilot's frozen CLI invokes child tools; keep the complete runtime
    # directory beside the launcher instead of rebuilding a self-extracting EXE.
    from portable_exe_support import detect_python_qt, python_package_settings
    py_settings = python_package_settings(source)
    use_onedir = is_pilotage or (portable_exe_mode and (
        py_settings.get('mode') == 'onedir' or detect_python_qt(source)
    ))
    use_nuitka = portable_exe_mode and spec is None and not is_pilotage and py_settings.get('packager') == 'nuitka'
    if use_nuitka:
        try:
            subprocess.run([*python_cmd, '-m', 'nuitka', '--version'], cwd=work, check=True, capture_output=True, timeout=20)
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise ValueError('Seçilen Nuitka derleyicisi Python ortamında kurulu değil.') from exc
        nuitka_mode = '--standalone' if (use_onedir or py_settings.get('mode') == 'standalone') else '--onefile'
        command = [*python_cmd, '-m', 'nuitka', nuitka_mode, '--assume-yes-for-downloads',
                   '--output-dir=' + str(dist), '--output-filename=' + args.name + '.exe']
        if args.window:
            command.append('--windows-console-mode=disable')
        if hasattr(args, 'build_tools'):
            args.build_tools.append({'tool': 'Nuitka', 'invocation': [*python_cmd, '-m', 'nuitka']})
    else:
        command = [*python_cmd, '-m', 'PyInstaller', '--noconfirm', '--clean',
                   '--onedir' if use_onedir else '--onefile',
                   '--name', args.name, '--distpath', str(dist),
                   '--workpath', str(work / 'build'), '--specpath', str(work)]
    if not use_nuitka:
        if requirements.is_file() and not use_installed:
            command += ['--paths', str(dependencies)]
        if is_pilotage:
            for path in source_paths:
                command += ['--paths', str(path)]
        elif (source / 'packpilot_core' / 'modules').is_dir():
            command += ['--paths', str(source / 'packpilot_core' / 'modules')]
        for module in args.python_startup_checks['dynamic_imports']:
            command += ['--hidden-import', module]
    # The project-local workflow.py is not the third-party 'workflow' distribution.
    # PyInstaller contrib hook-workflow.py calls copy_metadata('workflow') and crashes
    # when only the local module exists. Override that hook only for local projects.
    if not use_nuitka and ((source / 'workflow.py').is_file() or
                           (is_pilotage and (source / 'src/release/workflow.py').is_file())):
        hooks = work / 'pyinstaller-hooks'
        hooks.mkdir(parents=True, exist_ok=True)
        (hooks / 'hook-workflow.py').write_text(
            '# Local workflow.py has no distribution metadata to copy.\n',
            encoding='utf-8',
        )
        command += ['--additional-hooks-dir', str(hooks)]
    # Freeze Package Pilotage's own runtime resources and CLI scripts. Its GUI
    # invokes many child .py tools; a onefile executable has no external Python
    # interpreter, so the bundled entrypoint must dispatch these commands.
    if is_pilotage:
        if entry.name == 'frozen_bootstrap.py':
            # Dynamic import preserves the bundled, fully working baseline main.
            # The signed external finder is installed before that import.
            command += ['--hidden-import', 'main']
        # Explicitly keep testing frameworks out of PackPilot's frozen runtime.
        # Do not apply this policy to third-party Python projects, which may
        # intentionally import a similarly named module.
        for module in ('pytest', '_pytest', 'pytestqt'):
            command += ['--exclude-module', module]
        # Tauri JSON5/TOML parsers are imported lazily inside adapters; freeze them
        # explicitly and fail the build if the build environment lacks them.
        try:
            _ge().run([*python_cmd, '-c', 'import json5, tomlkit; print(json5.__version__, tomlkit.__version__)'],
                      source, env=env, timeout=30)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError('PackPilot frozen derlemesi için json5 ve tomlkit kurulu olmalı.') from exc
        for module in ('json5', 'tomlkit'):
            command += ['--hidden-import', module, '--collect-submodules', module]
        payload = work / 'pilotage-runtime'
        payload.mkdir()
        for path in source.glob('*.py'):
            if path.name.startswith('test_'):
                continue
            if path.is_symlink() or not path.is_file():
                raise ValueError('Paketleme betiği kaynak yolu güvenli değil: ' + path.name)
            shutil.copy2(path, payload / path.name)
        from signed_code_overlay import package_python_files
        for path in package_python_files(source):
            relative = path.relative_to(source.absolute())
            destination = payload / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, destination)
            module = '.'.join(relative.with_suffix('').parts)
            if module.endswith('.__init__'):
                module = module.removesuffix('.__init__')
            command += ['--hidden-import', module]
        # Local validation schemas are runtime data, not signed Python modules.
        schemas = source / 'packpilot_core' / 'schemas'
        if schemas.is_dir():
            for path in (schemas, *schemas.rglob('*')):
                from local_source_prepare import _path_has_link_component
                if _path_has_link_component(path):
                    raise ValueError('PackPilot schema path contains a link: ' + str(path))
            shutil.copytree(schemas, payload / 'packpilot_core' / 'schemas', dirs_exist_ok=True)
        assets = source / 'assets'
        if not assets.is_dir() or assets.is_symlink():
            raise ValueError('Paketleme Merkezi için assets klasörü eksik veya bağlantı.')
        for item in assets.rglob('*'):
            if item.is_symlink() or item.is_junction():
                raise ValueError('Paket kaynaklarında bağlantı bulunamaz: ' + str(item))
        shutil.copytree(assets, payload / 'assets')
        for name in ('VERSION.txt', 'metadata/VERSION.txt', 'PACKAGE_INFO.json', 'metadata/PACKAGE_INFO.json',
                     'packpilot-package.json', 'pilotage-package.json',
                     'update-policy.json', 'package-pilotage-update.pub', 'assets/keys/package-pilotage-update.pub'):
            item = source / name
            if item.is_file() and not item.is_symlink():
                target_item = payload / name
                target_item.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, target_item)
        (payload / 'VERSION.txt').write_text(args.version + '\n', encoding='utf-8')
        (payload / 'metadata').mkdir(parents=True, exist_ok=True)
        (payload / 'metadata' / 'VERSION.txt').write_text(args.version + '\n', encoding='utf-8')
        for identity_file in (payload / 'metadata' / 'PACKAGE_INFO.json', payload / 'PACKAGE_INFO.json'):
            if identity_file.is_file():
                data = json.loads(identity_file.read_text(encoding='utf-8-sig'))
                data['version'] = args.version
                identity_file.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        # Use the normal Setup; a separate updater executable is not required.
        args.delivery_identity['install_scope'] = 'current-user'
        command += ['--add-data', str(payload) + os.pathsep + '.']
    elif not use_nuitka:
        # A generic Python project may need more than its assets directory.
        # Strictly reject linked resource trees; only include known resource roots.
        from runtime_payload_adapters import python_resources
        for absolute, relative in python_resources(source):
            command += ['--add-data', absolute + os.pathsep + relative]
        if getattr(args, 'release_config_binding', None):
            command += ['--add-data', str(source / 'release-config.json') + os.pathsep + '.']
    if args.window and not use_nuitka:
        command.append('--windowed')
    from generic_windows_setup import choose_icon, write_version_info
    from windows_icon import prepare_icon
    windows_icon = prepare_icon(choose_icon(source, args.icon), work / 'application-multisize.ico')
    if not use_nuitka:
        command += ['--icon', str(windows_icon),
                    '--version-file', str(write_version_info(work / 'version-info.txt', args.name,
                                                            args.version, args.publisher,
                                                            description=getattr(args, 'delivery_identity', {}).get('description'),
                                                            url=getattr(args, 'delivery_identity', {}).get('url', '')))]
    else:
        command += ['--windows-icon-from-ico=' + str(windows_icon)]
    build_env = env
    if args.python_startup_checks['qt_window_probe']:
        # Qt uses the Windows ICU ABI. Prevent PyInstaller from collecting
        # incompatible ICU DLLs exposed by unrelated tools on PATH.
        system_directory = Path(os.environ['SystemRoot']) / 'System32'
        paths = env.get('PATH', '').split(os.pathsep)
        safe_paths = []
        for item in paths:
            directory = Path(item.strip('"'))
            if (directory / 'icuuc.dll').is_file() and directory.resolve() != system_directory.resolve():
                print(f'Derleme DLL aramasından çıkarıldı: {directory}', flush=True)
                continue
            safe_paths.append(item)
        build_env = {**env, 'PATH': os.pathsep.join(safe_paths)}
    from packaging_contract import emit_progress
    emit_progress('python-build')
    from process_tree import run_owned_command_streaming
    milestones = _ge().PyInstallerMilestones()
    if spec is not None:
        print('Seçilen PyInstaller tarifi: ' + spec.relative_to(source).as_posix(), flush=True)
        command = [*python_cmd, '-m', 'PyInstaller', '--noconfirm', '--clean',
                   '--distpath', str(dist), '--workpath', str(work / 'build')]
    run_owned_command_streaming([*command, str(spec or entry)], cwd=source, env={
        **build_env, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'},
        timeout=3600, cancelled=_ge()._CANCELLED.get(), on_line=milestones.accept)
    if spec is not None:
        outputs = sorted(dist.iterdir())
        if len(outputs) != 1:
            raise ValueError('PyInstaller tarifi tek bir uygulama çıkarmalı.')
        result = outputs[0]
        if result.is_dir():
            from generic_windows_setup import installer_compiler
            if not portable_exe_mode and installer_compiler(args.package_format) is None:
                raise ValueError('Dizin üreten PyInstaller tarifi için Setup biçimini seçin.')
            exes = sorted(result.glob('*.exe'))
            preferred = result / (result.name + '.exe')
            result = preferred if preferred.is_file() else (exes[0] if len(exes) == 1 else preferred)
            args.pilotage_installed_payload = result.parent
            if portable_exe_mode:
                args.portable_payload_dir = result.parent
        from local_source_prepare import _path_has_link_component
        if result.suffix.casefold() != '.exe' or _path_has_link_component(result):
            raise ValueError('PyInstaller tarifi güvenli bir Windows EXE üretmedi.')
    elif use_nuitka:
        dist_dirs = sorted(p for p in dist.iterdir() if p.is_dir() and p.name.endswith('.dist'))
        if dist_dirs:
            exes = sorted(dist_dirs[0].glob('*.exe'))
            if len(exes) != 1:
                raise ValueError('Nuitka standalone çıktısında tek ana EXE doğrulanamadı.')
            result = exes[0]
            args.portable_payload_dir = dist_dirs[0]
        else:
            result = dist / (args.name + '.exe')
    else:
        result = (dist / args.name / (args.name + '.exe') if use_onedir
                  else dist / (args.name + '.exe'))
    _ge().verify_windows_pe(result)
    if (is_pilotage or use_onedir) and spec is None and not use_nuitka:
        # The common Inno builder or portable stager copies this directory as a verified tree.
        args.pilotage_installed_payload = result.parent
        if portable_exe_mode:
            args.portable_payload_dir = result.parent
    # The EXE share is earned only after checking the actual PE artifact.
    _ge().verified_build_work('python-exe-created', .57, .13, 'PyInstaller EXE oluşturuldu ve PE doğrulandı')
    if getattr(args,'delivery_identity',None):
        from native_metadata import ensure_generated_identity
        args.application_metadata=ensure_generated_identity(result,args.delivery_identity,windows_icon,work_root=work)
    digest = sha256(result)
    _ge().verified_build_work('python-exe-metadata', .70, .10, 'EXE kimliği ve dosya özeti doğrulandı')
    _ge().check_cancel(args)
    if is_pilotage:
        # Initialize our frozen Qt GUI without starting a persistent window.
        smoke_home = work / 'smoke-home'
        smoke_home.mkdir()
        smoke_env = {**build_env, 'QT_QPA_PLATFORM': 'offscreen', 'USERPROFILE': str(smoke_home)}
        _ge().verify_exe_launch(result, work, smoke_env, (['--pilotage-smoke-test'], 90, 0))
        # A frozen GUI can open successfully while its modular internal CLI
        # dispatcher is broken. Exercise it without running packaging/publishing.
        if (source / 'src/packaging/generic_exe.py').is_file():
            _ge().verify_exe_launch(result, work, smoke_env,
                                    (['--pilotage-cli', 'src/packaging/generic_exe.py',
                                      '--help'], 90, 0))
            print('WINDOWS_INTERNAL_CLI_VERIFIED=PackPilot modular CLI passed.', flush=True)

    if launch_check is not None:
        _ge().verify_exe_launch(result, work, env, launch_check)
    if is_pilotage or launch_check is not None:
        args.runtime_smoke_passed = True
        print('WINDOWS_RUNTIME_SMOKE_VERIFIED=EXE açılış kontrolü geçti.', flush=True)
    _ge().check_cancel(args)
    _ge().run_compiled_tests(args, source, result, work, env)
    if tested is None and getattr(args, 'compiled_test_evidence', None):
        tested = True
    _ge().check_cancel(args)
    if sha256(result) != digest:
        raise ValueError('EXE, proje testleri sırasında değişti.')
    from release_config_binding import verify_python_payload
    verify_python_payload(args, source, result)
    _ge().verified_build_work('python-validation-passed', .80, .20, 'Çalıştırma ve proje test kontrolleri tamamlandı')
    return result, tested


def python_project_checks(python_cmd, source, entry, env, work, args, *, include_pytest=True, emit=None):
    """Run project tests and explicit examples discovered in source and documentation."""
    import ast

    if emit is None:
        def emit(message):
            print(message, flush=True)

    commands = []
    tests = source / 'tests'
    from packpilot_core.adapters.self_source import has_packpilot_audit_runner
    pilotage_suite = has_packpilot_audit_runner(source)
    if include_pytest and tests.is_dir() and any(tests.rglob('test_*.py')):
        # Build-gating project tests stop at first failing case; the independent
        # Test Center may continue to collect every failure by operator choice.
        pytest_args = ['-v', '--tb=short', '--show-capture=no', '--maxfail=1', 'tests',
                       '-p', 'packaging_test_progress']
        shutil.copy2(Path(__file__).resolve().parents[2] / 'src' / 'packaging' / 'packaging_test_progress.py', work / 'packaging_test_progress.py')
        env = {**env, 'PYTHONPATH': str(work) + os.pathsep + env.get('PYTHONPATH', '')}
        if pilotage_suite:
            command = [*python_cmd, str(source / 'tools/run_audit_tests.py'), *pytest_args,
                       '--basetemp', str(work / 'project-test-temp'), '-p', 'no:cacheprovider',
                       '--pilotage-disposable-tests']
        else:
            command = [*python_cmd, '-m', 'pytest', *pytest_args]
        commands.append(('pytest', 'tests', command))

    # Top-level modules can be imported by doctest without guessing package names.
    modules = [entry, *(path for path in sorted(source.glob('*.py'))
                        if path != entry and not path.name.startswith(('test_', '_')))]
    for path in modules:
        try:
            syntax = compile(path.read_bytes(), str(path), 'exec', flags=ast.PyCF_ONLY_AST)
        except (OSError, SyntaxError):
            continue
        for node in ast.walk(syntax):
            if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            example = ast.get_docstring(node)
            if example and any(line.lstrip().startswith('>>> ') for line in example.splitlines()):
                commands.append(('doctest', path.relative_to(source).as_posix(),
                                 [*python_cmd, '-m', 'doctest', str(path)]))
                break

    readme = next((path for path in sorted(source.iterdir())
                   if path.name.casefold() == 'readme.md' and path.is_file()), None)
    if readme is not None:
        documentation = readme.read_text(encoding='utf-8-sig', errors='replace')
        blocks = re.findall(r'^```pycon[ \t]*\r?\n(.*?)^```[ \t]*$', documentation,
                            flags=re.MULTILINE | re.DOTALL)
        examples = [block.rstrip() for block in blocks
                    if any(line.lstrip().startswith('>>> ') for line in block.splitlines())]
        if examples:
            generated = work / 'readme-examples.txt'
            generated.write_text('\n\n'.join(examples) + '\n', encoding='utf-8')
            commands.append(('doctest', readme.name, [*python_cmd, '-m', 'doctest', str(generated)]))

    changed = getattr(args, 'changed_project_files', None)
    contract_error = None
    try:
        generated_contract = generate_python_contract_test(source, entry, work, changed or set())
    except (OSError, ValueError) as exc:
        contract_error = str(exc)
        emit(f'PROJECT_TESTS_FAILED=pilotage-behavior.json: {exc}')
    else:
        if generated_contract is not None:
            origin, script = generated_contract
            runner = 'generated-unittest' if origin == 'pilotage-behavior.json' else 'inferred-qt-window'
            commands.append((runner, origin, [*python_cmd, str(script)]))
    if changed is not None:
        changed_tests = any(path.startswith('tests/') for path in changed)

        def priority(item):
            runner, path, _ = item
            return not (path in changed or (runner == 'pytest' and changed_tests))

        commands.sort(key=priority)
        emit(f'Git HEAD ile karşılaştırılan değişiklik sayısı: {len(changed)}')
    args.project_test_plan = [{'runner': name, 'source': path} for name, path, _ in commands]
    emit('PROJECT_TEST_PLAN=' + json.dumps(args.project_test_plan, ensure_ascii=False))
    if not commands:
        return False if contract_error is not None else None

    passed = contract_error is None
    for name, path, command in commands:
        _ge().check_cancel(args)
        emit(f'Proje davranış testi çalıştırılıyor: {name} · {path}')
        try:
            _ge().run(command, source, env={**env, 'PYTHONUNBUFFERED': '1'},
                timeout=None if name == 'pytest' and pilotage_suite else 300)
            from generic_job_evidence import command_passed
            command_passed(name, command)
        except (OSError, subprocess.SubprocessError) as exc:
            emit(f'PROJECT_TESTS_FAILED={name} · {path}: {exc}')
            return False
    if passed:
        emit('PROJECT_TESTS_PASSED=Proje davranış testleri geçti.')
    return passed


def extension_build(args, work, source, files):
    version_pattern = re.compile(r'\d+\.\d+\.\d+(?:\.\d+)?\Z')
    manifest = json.loads((source / 'manifest.json').read_text(encoding='utf-8-sig'))
    version = manifest.get('version')
    if manifest.get('manifest_version') != 3 or not isinstance(version, str) or not version_pattern.fullmatch(version):
        raise ValueError('Chrome/Edge için geçerli Manifest V3 ve sürüm gerekli.')
    if args.window or args.icon:
        raise ValueError('Pencere ve simge seçenekleri yalnız Python projelerinde geçerli.')
    allowed = {'.html', '.js', '.mjs', '.css', '.png', '.svg', '.jpg', '.jpeg',
               '.gif', '.webp', '.ico', '.woff', '.woff2', '.wasm'}
    names = {'manifest.json'}
    names.update(name for name in files if Path(name).suffix.lower() in allowed
                 and not any(part.startswith('.') or part in {'test', 'tests'} for part in Path(name).parts))
    names.update(name for name in files if re.fullmatch(r'_locales/[^/]+/messages\.json', name))
    import fnmatch
    required = [manifest.get('background', {}).get('service_worker'),
                manifest.get('action', {}).get('default_popup'),
                manifest.get('options_ui', {}).get('page'), manifest.get('options_page')]
    required += list(manifest.get('icons', {}).values())
    for script in manifest.get('content_scripts', []):
        required.extend(script.get('js', []) + script.get('css', []))
    for group in manifest.get('web_accessible_resources', []):
        required.extend(group.get('resources', []))
    for pattern in filter(None, required):
        matches = {name for name in files if fnmatch.fnmatchcase(name, pattern.lstrip('/'))}
        if not matches or not matches.issubset(names):
            raise ValueError('Manifest kaynağı eksik veya paket dışında: ' + pattern)
    print('[4] Tarayıcı eklentisi ZIP paketi hazırlanıyor', flush=True)
    from packaging_contract import emit_progress
    emit_progress('technology-build')
    _ge().verified_build_work('extension-manifest-verified', 0., .15, 'Manifest V3 ve dosya bağımlılıkları doğrulandı')
    target = work / (args.name + '.zip')
    with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for index, name in enumerate(sorted(names), 1):
            archive.write(source / name, name)
            emit_progress('extension-files-archived', index, len(names), 'files',
                          work_offset=.15, work_share=.70)
    with zipfile.ZipFile(target) as verified:
        if verified.testzip() is not None or set(verified.namelist()) != names:
            raise ValueError('Eklenti ZIP bütünlüğü doğrulanamadı.')
    _ge().verified_build_work('extension-archive-verified', .85, .15, 'Eklenti ZIP bütünlüğü doğrulandı')
    return target
