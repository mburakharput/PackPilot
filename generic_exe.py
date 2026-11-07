"""Build an unsigned Windows candidate from an explicitly approved source."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import stat
import zipfile
import subprocess
import sys
from contextlib import contextmanager
from uuid import uuid4

from build_receipt import sha256, verify_windows_pe
from archive_source import is_source_archive, convert_to_zip
from local_source_prepare import (PROJECT_MARKERS, copy_project, project_root_for_entry,
                                  _file_manifest, _path_has_link_component, _source_fingerprint)
from path_safety import resolve_existing
from recovery_storage import write

REPO = re.compile(r'(?:https://github\.com/)?([A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+?)(?:\.git)?/?\Z')


def repository(value):
    match = REPO.fullmatch(value.strip())
    if not match or match[1].split('/')[1] in {'.', '..'}:
        raise ValueError('GitHub için sahip/depo veya https://github.com/sahip/depo girin.')
    return match[1]


def checked_file(root, relative):
    raw = root / relative
    target = resolve_existing(raw)
    if not target.is_relative_to(root) or raw.is_symlink() or not target.is_file():
        raise ValueError('Dosya proje klasörünün içinde olmalı.')
    return target


def choose_entry(source, explicit):
    if explicit:
        candidates = [checked_file(source, explicit)]
    else:
        candidates = [source / name for name in ('main.py', 'app.py', '__main__.py')
                      if (source / name).is_file()]
        if not candidates:
            from source_candidates import discover_candidates
            candidates = [checked_file(source, relative)
                          for relative in discover_candidates(source)['python_entries']]
        if not candidates:
            candidates = sorted(p for p in source.glob('*.py')
                                if not p.name.startswith(('test_', 'setup', 'conftest')))
    if len(candidates) != 1 or candidates[0].suffix.lower() != '.py':
        raise ValueError('Tek Python başlangıç dosyası belirlenemedi. Proje içindeki .py yolunu girin.')
    return candidates[0]


def run(command, cwd, **kwargs):
    timeout = kwargs.pop('timeout', None)
    if timeout is None:
        return subprocess.run(command, cwd=cwd, check=True, **kwargs)
    from process_tree import run_owned_command
    return run_owned_command(command, cwd=cwd, check=True, timeout=timeout, **kwargs)


def check_cancel(args):
    if args.cancel_file and args.cancel_file.exists():
        raise InterruptedError('İşlem aşama sonunda durduruldu.')


def is_reserved(name):
    return os.path.isreserved(name) if hasattr(os.path, 'isreserved') else Path(name).is_reserved()


def new_directory(parent, prefix):
    path = parent / (prefix + uuid4().hex)
    path.mkdir()
    return path


@contextmanager
def workspace(output):
    path = new_directory(output, 'pilotage-exe-')
    try:
        yield path
    finally:
        if path.is_symlink() or path.is_junction() or resolve_existing(path).parent != output:
            raise ValueError('Geçici çalışma klasörünün yolu değişti.')
        import time
        cleanup_error = None
        for delay in (0, 0.25, 0.5, 1, 2):
            if delay:
                time.sleep(delay)
            try:
                shutil.rmtree(path)
                cleanup_error = None
                break
            except OSError as exc:
                cleanup_error = exc
        if cleanup_error is not None:
            exc = cleanup_error
            print(f'WORKSPACE_CLEANUP=failed;path={path};error={exc}', flush=True)
            print('Geçici çalışma klasörü başka bir süreç tarafından kullanılıyor. '
                  'Paket ve test sonuçları ayrı kaydedildi.', flush=True)
        else:
            print('WORKSPACE_CLEANUP=completed', flush=True)


def unpack_project(archive_path, workspace_path):
    """Extract into an owned directory after checking the entire ZIP inventory."""
    if not zipfile.is_zipfile(archive_path):
        archive_path = convert_to_zip(archive_path, workspace_path / 'converted-source.zip')
    extracted = workspace_path / 'archive'
    extracted.mkdir()
    with zipfile.ZipFile(archive_path) as archive:
        members = archive.infolist()
        if len(members) > 20000 or sum(item.file_size for item in members) > 2 * 1024**3:
            raise ValueError('ZIP çok büyük. Proje klasörünü doğrudan seçin.')
        seen = set()
        spelling = {}
        for item in members:
            parts = item.filename.removesuffix('/').split('/')
            mode = stat.S_IFMT(item.external_attr >> 16)
            if (item.orig_filename != item.filename or mode not in (0, stat.S_IFREG, stat.S_IFDIR)
                    or item.flag_bits & 1 or any(
                        not part or part in ('.', '..') or part.endswith((' ', '.'))
                        or is_reserved(part) or any(ord(c) < 32 or c in '<>:"\\|?*' for c in part)
                        for part in parts)):
                raise ValueError('ZIP içinde güvenli olmayan dosya yolu veya bağlantı var.')
            normalized = '/'.join(parts).casefold()
            if normalized in seen:
                raise ValueError('ZIP içinde aynı dosya yolu birden çok kez kullanılmış.')
            seen.add(normalized)
            for index in range(1, len(parts) + 1):
                prefix = '/'.join(parts[:index])
                if spelling.setdefault(prefix.casefold(), prefix) != prefix:
                    raise ValueError('ZIP içinde harf büyüklüğü farklı çakışan yollar var.')
        for item in members:
            target = extracted.joinpath(*item.filename.removesuffix('/').split('/'))
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(item) as incoming, target.open('xb') as outgoing:
                    shutil.copyfileobj(incoming, outgoing)
    children = [path for path in extracted.iterdir() if path.name != '__MACOSX']
    if not children:
        raise ValueError('ZIP içinde proje dosyası bulunamadı.')
    while len(children) == 1 and children[0].is_dir():
        extracted = children[0]
        children = list(extracted.iterdir())
    return extracted


def package_name(value):
    name = value.strip()
    if name.lower().endswith('.exe'):
        name = name[:-4].rstrip()
    if (not name or len(name) > 64 or name.endswith('.') or is_reserved(name + '.exe')
            or any(ord(char) < 32 or char in '<>:"/\\|?*' for char in name)):
        raise ValueError('Paket adı 1–64 karakter olmalı ve Windows dosya adı kurallarına uymalı. Örnek: Benim Projem.')
    return name


def zip_project_entries(archive):
    from pathlib import PurePosixPath
    entries = {PurePosixPath(item.filename): item for item in archive.infolist()
               if not item.is_dir() and not item.filename.startswith('__MACOSX/')}
    prefix = PurePosixPath()
    while entries:
        first = {name.parts[0] for name in entries if name.parts}
        if len(first) != 1 or any(len(name.parts) < 2 for name in entries):
            break
        prefix /= next(iter(first))
        entries = {PurePosixPath(*name.parts[1:]): item for name, item in entries.items()}
    return prefix, entries


def preview_project_type(path):
    """Preview local source technology without executing code or unpacking a ZIP."""
    from pathlib import PurePosixPath
    from technology_detection import detect_project

    path = Path(path).expanduser()
    if is_source_archive(path) and not zipfile.is_zipfile(path):
        from archive_source import archive_names
        names = archive_names(path)
        if any(Path(name).suffix.lower() == '.py' for name in names):
            return 'python'
        if any(Path(name).suffix.lower() == '.csproj' for name in names):
            return 'dotnet'
        return 'unknown'
    if is_source_archive(path):
        with zipfile.ZipFile(path) as archive:
            _, entries = zip_project_entries(archive)
            root = {item.name for item in entries if len(item.parts) == 1}

            def metadata(filename):
                item = entries.get(PurePosixPath(filename))
                if item is None or item.file_size > 128 * 1024 or item.flag_bits & 1:
                    return {}
                data = json.loads(archive.read(item).decode('utf-8-sig'))
                return data if isinstance(data, dict) else {}

            kinds = set()
            if metadata('manifest.json').get('manifest_version') in (2, 3):
                kinds.add('browser-extension')
            if 'package.json' in root and 'browser-extension' not in kinds:
                package = metadata('package.json')
                deps = {key for group in ('dependencies', 'devDependencies', 'optionalDependencies')
                        for key in (package[group] if isinstance(package.get(group), dict) else {})}
                kinds.add('electron' if any(key == 'electron' or key.startswith('@electron-forge/')
                                            for key in deps) else
                          'web' if deps.intersection({'next', 'react', 'vue', 'vite'}) else 'node')
            if root.intersection({'requirements.txt', 'pyproject.toml', 'setup.py'}) or any(
                    name.endswith(('.py', '.spec')) for name in root) and not kinds:
                kinds.add('python')
            if 'CMakeLists.txt' in root:
                kinds.add('cpp')
            if any(name.suffix.lower() == '.csproj' for name in entries):
                kinds.add('dotnet')
            if root.intersection({'pom.xml', 'build.gradle', 'build.gradle.kts'}):
                kinds.add('java')
            return next(iter(kinds)) if len(kinds) == 1 else 'multiple' if kinds else 'unknown'
    if path.is_file() and path.suffix.lower() == '.py':
        return 'python'
    root = path if path.is_dir() else project_root_for_entry(path)
    kind = detect_project(root)['primary']
    return 'python' if kind == 'unknown' and any(root.glob('*.py')) else kind


def suggest_package_name(path):
    """Read small project metadata files without executing or extracting source."""
    import tomllib
    from pathlib import PurePosixPath

    path = Path(path).expanduser()
    fields = {
        'PACKAGE_INFO.json': ('name',),
        'package.json': ('productName', 'name'),
        'manifest.json': ('name',),
        'pyproject.toml': ('name',),
    }

    def name_from(read, available):
        for filename, keys in fields.items():
            if filename not in available:
                continue
            try:
                raw = read(filename)
                if not raw:
                    continue
                data = (tomllib.loads(raw.decode('utf-8-sig')).get('project', {})
                        if filename.endswith('.toml') else json.loads(raw.decode('utf-8-sig')))
                for key in keys:
                    value = data.get(key)
                    if isinstance(value, str) and not value.startswith('__MSG_'):
                        return package_name(value.rsplit('/', 1)[-1] if filename == 'package.json' else value)
            except (OSError, ValueError, AttributeError):
                continue
        return None

    try:
        if path.is_file() and path.suffix.lower() == '.zip':
            with zipfile.ZipFile(path) as archive:
                prefix, entries = zip_project_entries(archive)
                def read_zip(filename):
                    item = entries[PurePosixPath(filename)]
                    if item.file_size <= 128 * 1024 and not item.flag_bits & 1:
                        return archive.read(item)
                found = name_from(read_zip, {str(name) for name in entries})
                return found or package_name(prefix.name or path.stem)
        if path.is_dir() or path.is_file():
            root = path if path.is_dir() else project_root_for_entry(path)
            def read_local(filename):
                candidate = root / filename
                if not candidate.is_symlink():
                    with candidate.open('rb') as stream:
                        data = stream.read(128 * 1024 + 1)
                    if len(data) <= 128 * 1024:
                        return data
            found = name_from(read_local, fields)
            return found or package_name(path.name if path.is_dir() else path.stem)
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError, IndexError):
        pass
    return None


def build(args):
    if os.name != 'nt':
        raise ValueError('Bu paketleme akışı için Windows gerekli.')
    if not args.authorized:
        raise ValueError('Kaynak kodunu çalıştırmadan önce açık onay gerekli.')
    args.name = package_name(args.name)
    if _path_has_link_component(args.output) or args.source and _path_has_link_component(args.source):
        raise ValueError('Kaynak ve çıktı yolları bağlantı içeremez.')
    output = resolve_existing(args.output)
    if not output.is_dir():
        raise ValueError('Paket için bir çıktı klasörü seçin.')
    local = resolve_existing(args.source) if args.source else None
    if local is not None and not (local.is_file() or local.is_dir()):
        raise ValueError('Dosya veya klasör seçin.')
    selected_entry = None
    is_zip = bool(local and local.is_file() and is_source_archive(local))
    if local and local.is_file() and not is_zip:
        project = project_root_for_entry(local)
        if local.suffix.lower() != '.py':
            local = project
        elif any((project / marker).exists() for marker in PROJECT_MARKERS):
            selected_entry = local.relative_to(project).as_posix()
            local = project
    if local is not None and local.is_dir() and output.is_relative_to(local):
        raise ValueError('Çıktı klasörünü kaynak klasörünün dışında seçin.')
    commit = None
    with workspace(output) as work:
        source = work / 'source'
        metadata_root = None
        print('[1] Kaynak dosyaları hazırlanıyor', flush=True)

        def source_progress(message):
            check_cancel(args)
            print(message, flush=True)

        if args.github:
            repo = repository(args.github)
            checkout = work / 'checkout'
            url = 'https://github.com/' + repo + '.git'
            run(['git', '-c', 'core.hooksPath=NUL', '-c', 'protocol.file.allow=never',
                 'clone', '--depth', '1', '--', url, str(checkout)], work)
            commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=checkout, text=True).strip()
            metadata_root = checkout
            copy_project(checkout, source, progress=source_progress)
        elif is_zip:
            metadata_root = unpack_project(local, work)
            copy_project(metadata_root, source, progress=source_progress)
        elif local.is_file():
            source.mkdir()
            shutil.copy2(local, source / local.name)
        else:
            metadata_root = local
            copy_project(local, source, progress=source_progress)
        check_cancel(args)
        print('[2] Proje türü ve başlangıç dosyası belirleniyor', flush=True)
        from technology_detection import detect_project
        detected = detect_project(source)
        technology = detected['primary']
        if technology == 'unknown' and any(source.glob('*.py')):
            technology = 'python'
        if detected['issues']:
            raise ValueError(detected['issues'][0])
        files, _ = _file_manifest(source)
        source_hash = _source_fingerprint(files)
        print(f'Algılanan teknoloji: {technology}', flush=True)
        # Technology-neutral resource discovery. This never executes project code
        # or silently installs runtimes; unsupported ecosystems remain report-only.
        from universal_resource_audit import inspect_source
        resource_report = inspect_source(source)
        print('SOURCE_RESOURCE_AUDIT=' + json.dumps(resource_report, ensure_ascii=False), flush=True)
        # Some declared paths (Electron main, Next.js output) are generated at build time.
        # Report missing sources now; validate concrete deliverables after build instead.
        if resource_report['declared_resources_missing']:
            print('SOURCE_RESOURCE_REVIEW_REQUIRED=' + json.dumps(
                {'missing_or_generated': resource_report['declared_resources_missing']},
                ensure_ascii=False), flush=True)
        env = os.environ.copy()
        if metadata_root is not None:
            from project_build_inputs import required_public_settings, selected_values
            filename, names = required_public_settings(metadata_root, technology)
            if args.config_file and not names:
                raise ValueError('Seçili proje için bu yapılandırma dosyası gerekli görünmüyor.')
            if names:
                if args.config_file:
                    if _path_has_link_component(args.config_file):
                        raise ValueError('Yapılandırma dosyası yolu bağlantı içeremez.')
                    env.update(selected_values(args.config_file, names))
                missing = [key for key in names if not env.get(key)]
                if missing:
                    print('PROJECT_INPUT_REQUIRED=' + json.dumps({'filename': filename, 'fields': missing}), flush=True)
                    raise ValueError(f'{filename} dosyası gerekli. Eksik alanlar: ' + ', '.join(missing))
        from generic_windows_setup import choose_icon, resolve_version, installer_compiler, create_installer
        args.version = resolve_version(source, args.version)
        if args.entry and technology != 'python':
            raise ValueError('Başlangıç dosyası yalnız Python projelerinde seçilebilir.')
        if args.recipe and technology != 'dotnet':
            raise ValueError('Bu arayüzde --recipe yalnız .NET proje seçimi için destekleniyor.')
        is_python = bool(args.entry or selected_entry or technology == 'python')
        args.build_tools = []
        compiler = installer_compiler(args.package_format) if is_python else None
        if compiler:
            args.build_tools.append({'tool': 'Inno Setup', 'path': str(compiler)})
        if is_python and not compiler and args.package_format == 'auto':
            print('Inno Setup bulunamadı. Taşınabilir Windows EXE hazırlanıyor.', flush=True)
        print('[3] Proje hazırlığı ve testler', flush=True)
        if is_python:
            if local is not None and local.is_dir():
                args.changed_project_files = local_git_changes(local)
            entry = choose_entry(source, args.entry or selected_entry or (local.name if local and local.is_file() and not is_zip else None))
            artifact, tested = python_build(args, work, source, entry)
            technology = 'python'
            from candidate_validation import verify_candidate
            python_evidence = verify_candidate(artifact, 'python')
            print('CANDIDATE_INTEGRITY_VERIFIED=' + json.dumps({
                'technology': 'python', 'file_count': python_evidence['file_count'],
                'inventory_sha256': python_evidence['inventory_sha256'],
                'release_eligible': False}, ensure_ascii=False), flush=True)
            if compiler:
                check_cancel(args)
                artifact = create_installer(work, artifact, None, args.name, args.version,
                                            args.publisher, choose_icon(source, args.icon), compiler)
        elif technology == 'browser-extension':
            if args.package_format == 'setup':
                raise ValueError('Tarayıcı eklentisi için ZIP paketi seçin.')
            artifact, tested = extension_build(args, work, source, files), None
        else:
            artifact = planned_build(args, work, source, env)
            tested = None
        check_cancel(args)
        if artifact.suffix.lower() == '.exe':
            verify_windows_pe(artifact)
        else:
            with zipfile.ZipFile(artifact) as archive:
                if archive.testzip() is not None:
                    raise ValueError('Paket arşivi doğrulanamadı.')
        digest = sha256(artifact)
        print('BUILD_TOOLS=' + json.dumps(args.build_tools, ensure_ascii=False), flush=True)
        if not is_python and technology != 'browser-extension':
            tested = planned_project_checks(source, env)
            check_cancel(args)
        if tested is None:
            print('PROJECT_TESTS_SKIPPED=Tanımlı test bulunamadı.', flush=True)
        print('[5] Paket ve dosya özeti doğrulanıyor', flush=True)
        target_dir = new_directory(output, args.name + '-')
        target = target_dir / artifact.name
        shutil.copy2(artifact, target)
        if sha256(target) != digest:
            raise ValueError('Çıktı dosyası derlenen EXE ile eşleşmiyor.')
        write(target_dir / 'paket-kaydi.json', {
            'schema': 1, 'artifact': target.name, 'sha256': digest,
            'source_sha256': source_hash, 'github_commit': commit,
            'tests_passed': tested, 'technology': technology,
            'version': args.version, 'publisher': args.publisher,
            'signed': False, 'published': False,
            'runtime_smoke_passed': getattr(args, 'runtime_smoke_passed', None),
            'installation_verified': None,
            'build_tools': args.build_tools,
            'project_test_plan': getattr(args, 'project_test_plan', []),
            'python_startup_checks': getattr(args, 'python_startup_checks', None),
            'runtime_payload_evidence': getattr(args, 'runtime_payload_evidence', None),
        }, exclusive=True)
    print('FINAL_OUTPUT_VERIFIED=' + json.dumps({'artifact': str(target), 'sha256': digest}, ensure_ascii=False))
    print('TAMAMLANDI: Doğrulanmış, imzasız paket adayı hazır.', flush=True)


def builder_python():
    """Select a real interpreter when the GUI itself is a frozen Windows EXE."""
    if not getattr(sys, 'frozen', False):
        return [sys.executable]
    configured = os.environ.get('PILOTAGE_BUILD_PYTHON', '').strip()
    if configured:
        selected = Path(configured).expanduser()
        if not selected.is_file() or selected.suffix.lower() != '.exe':
            raise ValueError('PILOTAGE_BUILD_PYTHON geçerli bir Python yorumlayıcısını göstermeli.')
        return [str(selected)]
    launcher = shutil.which('py')
    if launcher:
        return [launcher, '-3']
    interpreter = shutil.which('python')
    if interpreter:
        return [interpreter]
    raise ValueError('EXE olarak çalışan Paketleme Merkezi için Python 3 kurulu olmalı. Python yorumlayıcısını seçin veya PILOTAGE_BUILD_PYTHON ayarlayın.')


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

    checks = {'direct_imports': sorted(required), 'dynamic_imports': sorted(dynamic),
              'unresolved_dynamic_imports': unresolved, 'qt_window_probe': 'PySide6' in required}
    print('PYTHON_STARTUP_CHECK_PLAN=' + json.dumps(checks, ensure_ascii=False), flush=True)
    if required:
        probe = work / 'pilotage_startup_probe.py'
        probe.write_text(
            'import importlib.util\n'
            f'missing = [name for name in {sorted(required)!r} if importlib.util.find_spec(name) is None]\n'
            'if missing:\n'
            '    raise SystemExit("Eksik başlangıç modülleri: " + ", ".join(missing))\n'
            + ('from PySide6.QtWidgets import QApplication, QWidget\n'
               'app = QApplication([])\n'
               'window = QWidget()\n'
               'window.show()\n'
               'app.processEvents()\n'
               'if not window.isVisible():\n'
               '    raise SystemExit("Qt pencere kontrolü başarısız.")\n'
               'window.close()\n' if checks['qt_window_probe'] else ''),
            encoding='utf-8',
        )
        probe_env = {**env, 'PYTHONPATH': os.pathsep.join(
            value for value in (str(entry.parent), env.get('PYTHONPATH')) if value)}
        if checks['qt_window_probe']:
            probe_env['QT_QPA_PLATFORM'] = 'offscreen'
        try:
            run([*python_cmd, str(probe)], source, env=probe_env, timeout=30)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ValueError('Python başlangıç kontrolü başarısız. Eksik modül veya Qt hatası için işlem günlüğünü inceleyin.') from exc
    print('PYTHON_STARTUP_CHECKS_PASSED=', flush=True)
    return checks


def python_build(args, work, source, entry):
    from importlib.metadata import PackageNotFoundError, version
    from importlib.util import find_spec

    launch_check = read_launch_check(source)
    python_cmd = builder_python()
    python_tool = {'tool': 'Python', 'path': python_cmd[0], 'arguments': python_cmd[1:]}
    pyinstaller_tool = {'tool': 'PyInstaller', 'invocation': [*python_cmd, '-m', 'PyInstaller']}
    if getattr(sys, 'frozen', False):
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
    print('Python başlangıç dosyası: ' + str(entry.relative_to(source)), flush=True)
    env = {**os.environ, 'PYTHONPATH': str(source)}
    dependencies = work / 'dependencies'
    requirements = source / 'requirements.txt'
    if requirements.is_file():
        run([*python_cmd, '-m', 'pip', 'install', '--target', str(dependencies),
             '-r', str(requirements)], source, env=env)
        env['PYTHONPATH'] += os.pathsep + str(dependencies)
    args.python_startup_checks = python_startup_checks(python_cmd, source, entry, work, env)
    check_cancel(args)
    print('[4] Windows EXE oluşturuluyor', flush=True)
    dist = work / 'dist'
    command = [*python_cmd, '-m', 'PyInstaller', '--noconfirm', '--clean',
               '--onefile', '--name', args.name, '--distpath', str(dist),
               '--workpath', str(work / 'build'), '--specpath', str(work)]
    if requirements.is_file():
        command += ['--paths', str(dependencies)]
    for module in args.python_startup_checks['dynamic_imports']:
        command += ['--hidden-import', module]
    # The project-local workflow.py is not the third-party 'workflow' distribution.
    # PyInstaller contrib hook-workflow.py calls copy_metadata('workflow') and crashes
    # when only the local module exists. Override that hook only for local projects.
    if (source / 'workflow.py').is_file():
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
    is_pilotage = all((source / name).is_file() for name in
                      ('main.py', 'visual_identity.py', 'frozen_cli.py', 'generic_exe.py'))
    if is_pilotage:
        payload = work / 'pilotage-runtime'
        payload.mkdir()
        for path in source.glob('*.py'):
            if path.name.startswith('test_'):
                continue
            if path.is_symlink() or not path.is_file():
                raise ValueError('Paketleme betiği kaynak yolu güvenli değil: ' + path.name)
            shutil.copy2(path, payload / path.name)
        assets = source / 'assets'
        if not assets.is_dir() or assets.is_symlink():
            raise ValueError('Paketleme Merkezi için assets klasörü eksik veya bağlantı.')
        for item in assets.rglob('*'):
            if item.is_symlink() or item.is_junction():
                raise ValueError('Paket kaynaklarında bağlantı bulunamaz: ' + str(item))
        shutil.copytree(assets, payload / 'assets')
        for name in ('VERSION.txt', 'PACKAGE_INFO.json'):
            item = source / name
            if item.is_file() and not item.is_symlink():
                shutil.copy2(item, payload / name)
        command += ['--add-data', str(payload) + os.pathsep + '.']
    else:
        # A generic Python project may need more than its assets directory.
        # Strictly reject linked resource trees; only include known resource roots.
        from runtime_payload_adapters import python_resources
        for absolute, relative in python_resources(source):
            command += ['--add-data', absolute + os.pathsep + relative]
    if args.window:
        command.append('--windowed')
    from generic_windows_setup import choose_icon, write_version_info
    command += ['--icon', str(choose_icon(source, args.icon)),
                '--version-file', str(write_version_info(work / 'version-info.txt', args.name,
                                                        args.version, args.publisher))]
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
    run([*command, str(entry)], source, env=build_env)
    result = dist / (args.name + '.exe')
    verify_windows_pe(result)
    digest = sha256(result)
    check_cancel(args)
    if is_pilotage:
        # Initialize our frozen Qt GUI without starting a persistent window.
        smoke_home = work / 'smoke-home'
        smoke_home.mkdir()
        smoke_env = {**build_env, 'QT_QPA_PLATFORM': 'offscreen', 'USERPROFILE': str(smoke_home)}
        verify_exe_launch(result, work, smoke_env, (['--pilotage-smoke-test'], 90, 0))
    if launch_check is not None:
        verify_exe_launch(result, work, env, launch_check)
    if is_pilotage or launch_check is not None:
        args.runtime_smoke_passed = True
        print('WINDOWS_RUNTIME_SMOKE_VERIFIED=EXE açılış kontrolü geçti.', flush=True)
    check_cancel(args)
    tested = python_project_checks(python_cmd, source, entry, env, work, args)
    check_cancel(args)
    if sha256(result) != digest:
        raise ValueError('EXE, proje testleri sırasında değişti.')
    return result, tested


def local_git_changes(source):
    """Read tracked and untracked paths scoped to the selected local folder."""
    git = shutil.which('git')
    if git is None:
        return None
    commands = (
        ['diff', '--no-ext-diff', '--no-textconv', '--name-only', '--relative', '-z', 'HEAD', '--', '.'],
        ['ls-files', '--others', '--exclude-standard', '-z', '--', '.'],
    )
    paths = set()
    try:
        for command in commands:
            result = subprocess.run([git, '--no-optional-locks', *command], cwd=source,
                                    capture_output=True, check=True, timeout=10)
            paths.update(name for name in result.stdout.decode('utf-8', errors='replace').split('\0')
                         if name)
    except (OSError, subprocess.SubprocessError):
        return None
    return paths


def infer_qt_window_cases(source, entry):
    import ast

    # Importing an entry as a module must use the same project root.
    if entry.parent != source or not entry.stem.isidentifier():
        return []
    syntax = ast.parse(entry.read_bytes(), filename=str(entry))
    widget_types = {'QWidget', 'QMainWindow', 'QDialog'}
    annotations = {alias.asname or alias.name for node in syntax.body
                   if isinstance(node, ast.ImportFrom) and node.module == 'PySide6.QtWidgets'
                   for alias in node.names if alias.name in widget_types}
    return [{'name': node.name, 'module': entry.stem, 'function': node.name,
             'args': [], 'qt': True, 'expected': {}}
            for node in syntax.body if isinstance(node, ast.FunctionDef)
            and node.name.startswith(('create_', 'build_', 'make_'))
            and isinstance(node.returns, ast.Name) and node.returns.id in annotations
            and not node.decorator_list
            and not (node.args.posonlyargs or node.args.args or node.args.kwonlyargs)]


def generate_python_contract_test(source, entry, work, changed):
    filename = 'pilotage-behavior.json'
    explicit = (source / filename).exists()
    if explicit:
        config = json.loads(checked_file(source, filename).read_text(encoding='utf-8-sig'))
    else:
        cases = infer_qt_window_cases(source, entry)
        if not cases:
            return None
        filename = entry.relative_to(source).as_posix()
        config = {'cases': cases[:32]}
    if not isinstance(config, dict) or config.keys() != {'cases'}:
        raise ValueError('Yalnızca cases alanı bekleniyor.')
    cases = config['cases']
    if not isinstance(cases, list) or not 1 <= len(cases) <= 32:
        raise ValueError('1–32 davranış senaryosu gerekli.')
    names = set()
    for case in cases:
        fields = {'name', 'module', 'function', 'args', 'expected'}
        if not isinstance(case, dict) or case.keys() - {'qt', 'click', 'actions'} != fields:
            raise ValueError('Her senaryo name, module, function, args ve expected alanlarını içermeli.')
        if type(case.get('qt', False)) is not bool:
            raise ValueError('qt alanı true veya false olmalı.')
        if 'click' in case and (not case.get('qt') or not isinstance(case['click'], str)
                                or not case['click'].strip()):
            raise ValueError('click alanı Qt senaryosundaki düğmenin objectName değeri olmalı.')
        if 'actions' in case:
            actions = case['actions']
            if (not case.get('qt') or 'click' in case or not isinstance(actions, list)
                    or not 1 <= len(actions) <= 16):
                raise ValueError('Qt senaryosunda click veya 1–16 actions adımı kullanılabilir.')
            for action in actions:
                if (not isinstance(action, dict) or action.keys() not in ({'click'}, {'input', 'text'})
                        or any(not isinstance(value, str) or len(value) > 1024 or '\x00' in value
                               for value in action.values())
                        or not (action.get('click') or action.get('input'))):
                    raise ValueError('Qt adımı click veya input ve text alanlarını içermeli.')
        if case.get('qt'):
            expected = case['expected']
            if (not isinstance(expected, dict) or expected.keys() - {'title', 'labels'}
                    or (explicit and not isinstance(expected.get('title'), str))
                    or not isinstance(expected.get('labels', {}), dict)
                    or any(not name or not isinstance(text, str)
                           for name, text in expected.get('labels', {}).items())):
                raise ValueError('Qt senaryosunda expected.title ve isteğe bağlı expected.labels gerekli.')
        name, module, function = case['name'], case['module'], case['function']
        if (not isinstance(name, str) or not name.strip() or name in names
                or not isinstance(module, str) or not module.isidentifier()
                or not isinstance(function, str) or not function.isidentifier()
                or not isinstance(case['args'], list)):
            raise ValueError('Senaryo adı, modül, işlev veya argümanlar geçersiz.')
        checked_file(source, module + '.py')
        names.add(name)
    cases.sort(key=lambda case: case['module'] + '.py' not in changed)
    generated = work / 'pilotage_generated_behavior.py'
    generated.write_text(
        'import importlib\nimport json\nimport os\nimport sys\nimport unittest\n'
        'from pathlib import Path\n'
        f'ROOT = Path({str(source)!r})\n'
        'sys.path.insert(0, str(ROOT))\n'
        f'CASES = json.loads({json.dumps(cases, ensure_ascii=True, allow_nan=False)!r})\n'
        'class BehaviorChecks(unittest.TestCase):\n'
        '    def test_cases(self):\n'
        '        for case in CASES:\n'
        '            with self.subTest(case=case["name"]):\n'
        '                module = importlib.import_module(case["module"])\n'
        '                self.assertEqual(Path(module.__file__).resolve(), ROOT / (case["module"] + ".py"))\n'
        '                factory = getattr(module, case["function"])\n'
        '                if case.get("qt"):\n'
        '                    self.check_qt_window(factory, case)\n'
        '                else:\n'
        '                    result = factory(*case["args"])\n'
        '                    self.assertEqual(json.dumps(result, sort_keys=True, allow_nan=False),\n'
        '                                     json.dumps(case["expected"], sort_keys=True, allow_nan=False))\n'
        '    def check_qt_window(self, factory, case):\n'
        '        os.environ["QT_QPA_PLATFORM"] = "offscreen"\n'
        '        from PySide6.QtTest import QTest\n'
        '        from PySide6.QtCore import Qt\n'
        '        from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QPushButton, QWidget\n'
        '        app = QApplication.instance() or QApplication([])\n'
        '        window = factory(*case["args"])\n'
        '        self.assertIsInstance(window, QWidget)\n'
        '        try:\n'
        '            window.show()\n'
        '            app.processEvents()\n'
        '            self.assertTrue(window.isVisible())\n'
        '            actions = case.get("actions", [])\n'
        '            if "click" in case:\n'
        '                actions = [{"click": case["click"]}]\n'
        '            for action in actions:\n'
        '                if "click" in action:\n'
        '                    name = action["click"]\n'
        '                    button = window.findChild(QPushButton, name)\n'
        '                    self.assertIsNotNone(button, name)\n'
        '                    self.assertTrue(button.isVisible() and button.isEnabled(), name)\n'
        '                    QTest.mouseClick(button, Qt.MouseButton.LeftButton)\n'
        '                else:\n'
        '                    name = action["input"]\n'
        '                    field = window.findChild(QLineEdit, name)\n'
        '                    self.assertIsNotNone(field, name)\n'
        '                    self.assertTrue(field.isVisible() and field.isEnabled() and not field.isReadOnly(), name)\n'
        '                    field.setFocus()\n'
        '                    field.selectAll()\n'
        '                    field.insert(action["text"])\n'
        '                    self.assertEqual(field.text(), action["text"], name)\n'
        '                app.processEvents()\n'
        '            if "title" in case["expected"]:\n'
        '                self.assertEqual(window.windowTitle(), case["expected"]["title"])\n'
        '            for name, text in case["expected"].get("labels", {}).items():\n'
        '                label = window.findChild(QLabel, name)\n'
        '                self.assertIsNotNone(label, name)\n'
        '                self.assertTrue(label.isVisible(), name)\n'
        '                self.assertEqual(label.text(), text)\n'
        '        finally:\n'
        '            window.close()\n'
        'if __name__ == "__main__":\n'
        '    unittest.main()\n',
        encoding='utf-8',
    )
    return filename, generated


def python_project_checks(python_cmd, source, entry, env, work, args, *, include_pytest=True, emit=None):
    """Run project tests and explicit examples discovered in source and documentation."""
    import ast

    if emit is None:
        def emit(message):
            print(message, flush=True)

    commands = []
    tests = source / 'tests'
    pilotage_suite = all((source / filename).is_file() for filename in
                         ('main.py', 'frozen_cli.py', 'generic_exe.py', 'tools/run_audit_tests.py'))
    if include_pytest and tests.is_dir() and any(tests.rglob('test_*.py')):
        pytest_args = ['-v', '--tb=short', 'tests']
        if pilotage_suite:
            command = [*python_cmd, str(source / 'tools/run_audit_tests.py'), *pytest_args,
                       '--basetemp', str(work / 'project-test-temp'), '-p', 'no:cacheprovider']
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
        check_cancel(args)
        emit(f'Proje davranış testi çalıştırılıyor: {name} · {path}')
        try:
            run(command, source, env={**env, 'PYTHONUNBUFFERED': '1'},
                timeout=900 if name == 'pytest' and pilotage_suite else 300)
        except (OSError, subprocess.SubprocessError) as exc:
            emit(f'PROJECT_TESTS_FAILED={name} · {path}: {exc}')
            passed = False
    if passed:
        emit('PROJECT_TESTS_PASSED=Proje davranış testleri geçti.')
    return passed


def extension_build(args, work, source, files):
    from paketleyici import VERSION
    manifest = json.loads((source / 'manifest.json').read_text(encoding='utf-8-sig'))
    version = manifest.get('version')
    if manifest.get('manifest_version') != 3 or not isinstance(version, str) or not VERSION.fullmatch(version):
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
    target = work / (args.name + '.zip')
    with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(names):
            archive.write(source / name, name)
    return target


def planned_build(args, work, source, env):
    from generic_build_plan import plan_candidate
    planned = plan_candidate(source, work, selected_recipe=getattr(args, "recipe", None))
    kind = planned['output_kind']
    if planned['issues'] or kind not in {
        'dotnet-publish-directory-candidate', 'cpp-build-directory-candidate',
        'electron-installer-candidate', 'web-build-candidate', 'java-package-candidate',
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
    if args.window:
        raise ValueError('Konsol penceresi seçeneği yalnız Python projelerinde geçerli.')
    windows_payload = kind in {'dotnet-publish-directory-candidate', 'cpp-build-directory-candidate'}
    launch_check = read_launch_check(source) if windows_payload else None
    if args.package_format == 'setup' and not windows_payload and kind != 'electron-installer-candidate':
        raise ValueError('Bu proje türü Windows kurulum dosyası üretmiyor. Otomatik paket seçin.')
    from generic_windows_setup import choose_icon, create_installer, installer_compiler
    compiler = installer_compiler(args.package_format) if windows_payload else None
    if compiler:
        args.build_tools.append({'tool': 'Inno Setup', 'path': str(compiler)})
    if windows_payload and not compiler and args.package_format == 'auto':
        print('Inno Setup bulunamadı. EXE ve destek dosyaları ZIP olarak hazırlanıyor.', flush=True)
    print(f"[4] Paket oluşturuluyor · {planned['engine']}", flush=True)
    for command in planned['steps']:
        check_cancel(args)
        if command[0] == 'npx.cmd':
            command = [command[0], '--no-install', *command[1:]]
        run(command, source, env=env)
    candidates = {
        'dotnet-publish-directory-candidate': [work / 'publish'],
        'cpp-build-directory-candidate': [work / 'cmake-build' / 'Release'],
        'electron-installer-candidate': [source / 'dist', source / 'out' / 'make'],
        'web-build-candidate': [source / 'out', source / 'dist', source / 'build', source / '.next'],
        'java-package-candidate': [source / 'target', source / 'build' / 'libs'],
    }[kind]
    available = [p for p in candidates if p.is_dir()]
    if len(available) != 1:
        raise ValueError('Tek bir paket çıktı klasörü doğrulanamadı.')
    folder = available[0]
    if not resolve_existing(folder).is_relative_to(work) or folder.is_junction() or folder.is_symlink():
        raise ValueError('Paket çıktı klasörü güvenli değil.')
    # A Next.js standalone server needs static/public files alongside server.js.
    # Do not mistake a raw .next directory for a deployable standalone bundle.
    if kind == 'web-build-candidate' and folder.name == '.next' and (folder / 'standalone').is_dir():
        from runtime_payload_adapters import prepare_nextjs_standalone
        folder = prepare_nextjs_standalone(source, folder, work / 'nextjs-standalone-payload')
        print('NEXTJS_STANDALONE_RESOURCES_STAGED=public and .next/static', flush=True)
    # One shared, fail-closed integrity gate for the supported build adapters.
    if kind in ('electron-installer-candidate', 'dotnet-publish-directory-candidate',
                'web-build-candidate'):
        from candidate_validation import verify_candidate
        adapter = ('electron' if kind == 'electron-installer-candidate' else
                   'dotnet' if kind == 'dotnet-publish-directory-candidate' else
                   'nextjs' if (folder.name == '.next' or folder.name == 'nextjs-standalone-payload') else 'node')
        evidence = verify_candidate(folder, adapter, output_kind=kind)
        from runtime_payload_adapters import verify_runtime_payload
        runtime_evidence = verify_runtime_payload(folder, adapter, source=source)
        args.runtime_payload_evidence = runtime_evidence
        print('RUNTIME_PAYLOAD_VERIFIED=' + json.dumps(runtime_evidence, ensure_ascii=False), flush=True)
        print('CANDIDATE_INTEGRITY_VERIFIED=' + json.dumps({
            'technology': adapter, 'file_count': evidence['file_count'],
            'inventory_sha256': evidence['inventory_sha256'],
            'release_eligible': False}, ensure_ascii=False), flush=True)
    if kind == 'electron-installer-candidate':
        if args.package_format == 'portable':
            raise ValueError('Bu Electron tarifi kurulum paketi üretir. Otomatik veya Windows kurulum dosyası seçin.')
        exes = sorted(p for p in folder.rglob('*.exe')
                      if not any(part.endswith('-unpacked') for part in p.relative_to(folder).parts))
        if len(exes) != 1:
            raise ValueError('Tek bir Electron kurulum EXE dosyası belirlenemedi.')
        return checked_file(folder, exes[0].relative_to(folder))
    files, _ = _file_manifest(folder)
    if kind in {'dotnet-publish-directory-candidate', 'cpp-build-directory-candidate'}:
        executables = [folder / name for name in files if name.lower().endswith('.exe')]
        if not executables:
            raise ValueError('Derleme çıktısında Windows EXE bulunamadı.')
        for exe in executables:
            verify_windows_pe(exe)
        if compiler or launch_check is not None:
            root_exes = [exe for exe in executables if exe.parent == folder]
            if len(root_exes) != 1:
                raise ValueError('Açılış veya kurulum için çıktı kökünde tek bir uygulama EXE’si gerekli.')
            executable = root_exes[0]
        if launch_check is not None:
            check_cancel(args)
            verify_exe_launch(executable, work, env, launch_check)
            check_cancel(args)
            if _file_manifest(folder)[0] != files:
                raise ValueError('Açılış kontrolü sırasında derleme çıktısı değişti.')
            args.runtime_smoke_passed = True
            print('WINDOWS_RUNTIME_SMOKE_VERIFIED=EXE açılış kontrolü geçti.', flush=True)
        if compiler:
            check_cancel(args)
            return create_installer(work, executable, folder, args.name, args.version,
                                    args.publisher, choose_icon(source, args.icon), compiler)
    elif kind == 'java-package-candidate':
        files = {name: data for name, data in files.items() if name.lower().endswith(('.jar', '.war'))}
    if not files:
        raise ValueError('Paket çıktı klasörü boş.')
    target = work / (args.name + '.zip')
    with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(files):
            archive.write(folder / name, name)
    return target


def planned_project_checks(source, env):
    from profile_test_cli import execute
    from process_tree import run_owned_command
    from test_recipes import NoTestRecipe

    try:
        execute('generic-project', source, '', source_analysis=False,
                runner=lambda command, **options: run_owned_command(
                    command, env=env, timeout=300, **options))
    except NoTestRecipe:
        return None
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f'PROJECT_TESTS_FAILED=Test tarifi: {exc}', flush=True)
        return False
    print('PROJECT_TESTS_PASSED=Proje davranış testleri geçti.', flush=True)
    return True


def verify_result(result):
    path = Path(result['artifact'])
    receipt = json.loads((path.parent / 'paket-kaydi.json').read_bytes())
    if (path.name != receipt['artifact'] or receipt['sha256'] != result['sha256']
            or path.is_symlink() or sha256(path) != receipt['sha256']):
        raise ValueError('Paket SHA-256 kaydıyla eşleşmiyor.')
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--source', type=Path)
    source.add_argument('--github')
    parser.add_argument('--entry')
    parser.add_argument('--recipe', help='Kaynak içindeki açıkça seçilmiş derleme tarifi')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--name', required=True)
    parser.add_argument('--icon', type=Path)
    parser.add_argument('--publisher', default='')
    parser.add_argument('--version', default='')
    parser.add_argument('--package-format', choices=('auto', 'setup', 'portable'), default='auto')
    parser.add_argument('--window', action='store_true')
    parser.add_argument('--authorized', action='store_true')
    parser.add_argument('--cancel-file', type=Path)
    parser.add_argument('--config-file', type=Path)
    try:
        build(parser.parse_args())
    except InterruptedError as exc:
        print(exc, file=sys.stderr)
        return 130
    except (OSError, ValueError, TypeError, AttributeError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        if isinstance(exc, subprocess.CalledProcessError):
            print(f'PAKET_HATASI=Derleme, bağımlılık veya test komutu başarısız oldu (kod {exc.returncode}). Ayrıntı işlem günlüğünde.', file=sys.stderr)
        else:
            print(f'PAKET_HATASI={exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
