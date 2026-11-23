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
from contextvars import ContextVar

_CANCELLED = ContextVar("packaging_cancelled", default=None)
_RECOVERY_JOB = ContextVar("packpilot_recovery_job", default=None)
_RECOVERY_ARTIFACT = ContextVar("packpilot_recovery_artifact", default=None)
_RECOVERY_PLAN = ContextVar("packpilot_recovery_plan", default=None)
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
    from operation_control import checkpoint
    checkpoint('Yerel komut öncesi', cancelled=_CANCELLED.get())
    timeout = kwargs.pop('timeout', 3600)
    kwargs['env'] = {**kwargs.get('env', os.environ),
                     'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'}
    from process_tree import run_owned_command
    return run_owned_command(command, cwd=cwd, check=True, timeout=timeout,
                             cancelled=_CANCELLED.get(), **kwargs)


def run_source_windows_recipe(command, cwd, **kwargs):
    """Stream source-owned compiler output with bounded failure diagnostics."""
    from collections import deque
    from operation_control import checkpoint
    from process_tree import run_owned_command_streaming
    checkpoint('Kaynak Windows derlemesi öncesi', cancelled=_CANCELLED.get())
    timeout = kwargs.pop('timeout', 3600)
    environment = {**kwargs.pop('env', os.environ),
                   'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'}
    lines = deque(maxlen=120)
    try:
        return run_owned_command_streaming(
            command, cwd=cwd, env=environment, timeout=timeout,
            cancelled=_CANCELLED.get(), on_line=lines.append, **kwargs)
    except subprocess.CalledProcessError as error:
        error.packpilot_lines = tuple(lines)
        raise


def verified_build_work(phase, offset, share, label):
    """Count only completed, observable work in the current build stage.

    These segments are bounded, ordered estimates; they are never a claim that
    an external compiler has reported its internal percentage.
    """
    from packaging_contract import emit_progress
    print('BUILD_WORK_STEP=' + json.dumps({'phase': phase, 'label': label},
                                          ensure_ascii=False), flush=True)
    return emit_progress(phase, 1, 1, 'steps',
                         work_offset=offset, work_share=share)


# PyInstaller 5/6 logs a milestone only after its corresponding archive is
# finished. Never count "Building ..." or "Analyzing ..." start messages.
_PYINSTALLER_MILESTONES = (
    ('analysis', re.compile(r'\bBuilding Analysis\b.*\bcompleted successfully\b', re.I),
     'python-analysis-complete', .15, .20, 'PyInstaller modül analizi tamamlandı'),
    ('pyz', re.compile(r'\bBuilding PYZ\b.*\bcompleted successfully\b', re.I),
     'python-pyz-complete', .35, .10, 'Python modül arşivi oluşturuldu'),
    ('pkg', re.compile(r'\bBuilding PKG\b.*\bcompleted successfully\b', re.I),
     'python-pkg-complete', .45, .12, 'Uygulama paket arşivi oluşturuldu'),
)


class PyInstallerMilestones:
    """Emit idempotent, ordered evidence; do not infer missing milestones."""
    def __init__(self):
        self.completed = set()

    def accept(self, line):
        for name, pattern, phase, offset, share, label in _PYINSTALLER_MILESTONES:
            if name not in self.completed and pattern.search(line):
                self.completed.add(name)
                verified_build_work(phase, offset, share, label)
                return name
        return None


def check_cancel(args):
    if args.cancel_file and args.cancel_file.exists():
        raise InterruptedError('İşlem aşama sonunda durduruldu.')
    from operation_control import checkpoint
    checkpoint('Paketleme aşama sınırı', cancelled=_CANCELLED.get())


def is_reserved(name):
    """Check Windows device names even when the source is inspected on Linux.

    The target artifact is Windows-only; host OS path rules must not decide
    whether a user-supplied ZIP is safe to extract on Windows.
    """
    if os.path.isreserved(name) if hasattr(os.path, 'isreserved') else False:
        return True
    stem = str(name).split('.', 1)[0].rstrip(' .').upper()
    return (stem in {'CON', 'PRN', 'AUX', 'NUL'} or
            bool(re.fullmatch(r'(?:COM|LPT)[1-9¹²³]', stem)))


def new_directory(parent, prefix):
    path = parent / (prefix + uuid4().hex)
    path.mkdir()
    return path


@contextmanager
def workspace(output, *, status=None):
    from owned_workspace import register, cleanup, failure
    from packaging_contract import emit_progress
    path = new_directory(output, 'pilotage-exe-')
    owner = register(path)
    job_token = _RECOVERY_JOB.set(None)
    artifact_token = _RECOVERY_ARTIFACT.set(None)
    plan_token = _RECOVERY_PLAN.set(None)
    try:
        yield path
    except BaseException:
        job, candidate = _RECOVERY_JOB.get(), _RECOVERY_ARTIFACT.get()
        if job is not None and (candidate is not None or _RECOVERY_PLAN.get() is not None):
            try:
                from artifact_recovery import recover, recover_planned_outputs
                if candidate is not None:
                    saved = recover(candidate, job, stage='post-build-validation')
                else:
                    planned = _RECOVERY_PLAN.get()
                    saved = recover_planned_outputs(path, job, engine=planned['engine'],
                                                    output_kind=planned['output_kind'])
            except (OSError, ValueError) as error:
                print('BUILD_RECOVERY_NOT_AVAILABLE=' + str(error)[:200], flush=True)
            else:
                print('BUILD_RECOVERY_PRESERVED=' + str(saved) +
                      ' (hata kanıtı; yayınlanabilir değil)', flush=True)
        raise
    finally:
        _RECOVERY_JOB.reset(job_token)
        _RECOVERY_ARTIFACT.reset(artifact_token)
        _RECOVERY_PLAN.reset(plan_token)
        emit_progress('cleanup', 0, 1, 'workspaces')
        try:
            cleanup(path, output, owner)
        except (OSError, ValueError) as exc:
            detail = failure(exc, path)
            if status is not None:
                status.update(detail)
            print('WORKSPACE_CLEANUP=failed;workspace path: ' + str(path)
                  + ';code=' + str(detail['code']) + ';reason=' + detail['reason'], flush=True)
            print('WORKSPACE_CLEANUP_DETAIL=' + json.dumps(detail, ensure_ascii=True), flush=True)
        else:
            if status is not None:
                status.update(status='completed', path=str(path))
            emit_progress('cleanup', 1, 1, 'workspaces')
            print('WORKSPACE_CLEANUP=completed', flush=True)


def validate_zip_inventory(archive):
    """Shared read-only validation used before preview and before extraction."""
    members = archive.infolist()
    if len(members) > 20000 or sum(item.file_size for item in members) > 2 * 1024**3:
        raise ValueError('ZIP çok büyük. Proje klasörünü doğrudan seçin.')
    seen, spelling, kinds = set(), {}, {}
    for item in members:
        raw = item.orig_filename.replace('\\', '/')
        path = item.filename.replace('\\', '/')
        parts = path.removesuffix('/').split('/')
        mode = stat.S_IFMT(item.external_attr >> 16)
        if (raw != path or mode not in (0, stat.S_IFREG, stat.S_IFDIR)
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
            directory = index < len(parts) or path.endswith('/')
            if prefix.casefold() in kinds and kinds[prefix.casefold()] != directory:
                raise ValueError('ZIP içinde dosya ve klasör yolları çakışıyor.')
            kinds[prefix.casefold()] = directory
    return members


def unpack_project(archive_path, workspace_path):
    """Extract into an owned directory after checking the entire ZIP inventory."""
    if not zipfile.is_zipfile(archive_path):
        archive_path = convert_to_zip(archive_path, workspace_path / 'converted-source.zip')
    extracted = workspace_path / 'archive'
    extracted.mkdir()
    with zipfile.ZipFile(archive_path) as archive:
        members = validate_zip_inventory(archive)
        for item in members:
            path = item.filename.replace('\\', '/')
            target = extracted.joinpath(*path.removesuffix('/').split('/'))
            if path.endswith('/'):
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(item) as incoming, target.open('xb') as outgoing:
                    shutil.copyfileobj(incoming, outgoing)
    children = [path for path in extracted.iterdir() if path.name != '__MACOSX']
    if not children:
        raise ValueError('ZIP içinde proje dosyası bulunamadı.')
    from project_roots import has_installer_directory, resolve_project_root
    while len(children) == 1 and children[0].is_dir() and not has_installer_directory(extracted):
        extracted = children[0]
        children = list(extracted.iterdir())
    return resolve_project_root(extracted)


def package_name(value):
    name = value.strip()
    if name.lower().endswith('.exe'):
        name = name[:-4].rstrip()
    if (not name or len(name) > 64 or name.endswith('.') or is_reserved(name + '.exe')
            or any(ord(char) < 32 or char in '<>:"/\\|?*' for char in name)):
        raise ValueError('Paket adı 1–64 karakter olmalı ve Windows dosya adı kurallarına uymalı. Örnek: Benim Projem.')
    return name


def zip_project_entries(archive):
    from project_roots import zip_project_entries as inspect_entries
    return inspect_entries(archive)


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
            from electron_project import inspect_reader
            names = {str(name) for name in entries}
            def read_small(name):
                item = entries[PurePosixPath(name)]
                if item.file_size > 128 * 1024 or item.flag_bits & 1:
                    raise ValueError('Electron metaverisi çok büyük veya şifreli.')
                return archive.read(item)
            if inspect_reader(names, read_small):
                return 'electron'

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
    from package_form_metadata import preview_fields
    desktop_name = preview_fields(str(path)).get('name')
    if desktop_name:
        return package_name(desktop_name)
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
    from generic_job_evidence import ACTIVE
    evidence_token = ACTIVE.set(None)
    token = _CANCELLED.set(lambda: bool(args.cancel_file and args.cancel_file.exists()))
    try:
        return _build(args)
    finally:
        _CANCELLED.reset(token)
        ACTIVE.reset(evidence_token)


def _build(args):
    if os.name != 'nt':
        raise ValueError('Bu paketleme akışı için Windows gerekli.')
    if not args.authorized:
        raise ValueError('Kaynak kodunu çalıştırmadan önce açık onay gerekli.')
    args.name = package_name(args.name or 'Proje testleri')
    if ((args.output and _path_has_link_component(args.output))
            or (args.source and _path_has_link_component(args.source))):
        raise ValueError('Kaynak ve çıktı yolları bağlantı içeremez.')
    test_only = getattr(args, 'test_only', False)
    inspect_only = getattr(args, 'inspect_only', False)
    from package_customization_rules import DEFAULTS, DEFAULT_SETUP_NAME_PATTERN, parse_preferences, validate_settings
    customization = parse_preferences(getattr(args, 'customization_json', None))
    approved_setup = None
    if getattr(args, 'approved_setup', None):
        from approved_setup import read
        approved, approved_setup = read(args.approved_setup, args.approved_setup_sha256)
        if (approved['name'], approved['version'], approved['publisher']) != (args.name, args.version, args.publisher):
            raise ValueError('Paket kimliği onaylanan betikle eşleşmiyor.')
        if approved['output'] and Path(approved['output']).resolve() != Path(args.output).resolve():
            raise ValueError('Çıktı klasörü onaylanan betikle eşleşmiyor.')
        customization = {key: approved[key] for key, default in DEFAULTS.items() if approved[key] != default}
    if args.package_format == 'portable':
        if customization.get('setup_name') == DEFAULT_SETUP_NAME_PATTERN:
            customization = {key: value for key, value in customization.items() if key != 'setup_name'}
        if customization:
            raise ValueError('Taşınabilir çıktı için kurulum özelleştirmeleri desteklenmiyor.')
        approved_setup = None
    elif (customization or approved_setup) and args.package_format == 'auto':
        args.package_format = 'setup'
    output = resolve_existing(args.output) if args.output else None
    if not (test_only or inspect_only) and (output is None or not output.is_dir()):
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
    if output is not None and local is not None and local.is_dir() and output.is_relative_to(local):
        raise ValueError('Çıktı klasörünü kaynak klasörünün dışında seçin.')
    commit = None
    source_git = {'commit_verified': False, 'commit_sha': None}
    cleanup_status = {}
    # Keep compiler/test paths short even when the final output is deeply nested.
    import tempfile
    work_parent = resolve_existing(tempfile.gettempdir())
    if _path_has_link_component(work_parent):
        raise ValueError('Geçici çalışma alanının üst yolu bağlantı içeremez.')
    with workspace(work_parent, status=cleanup_status) as work:
        source = work / 'source'
        metadata_root = None
        print('[1] Kaynak dosyaları hazırlanıyor', flush=True)

        def source_progress(message):
            check_cancel(args)
            if not message.startswith('PACKAGING_PROGRESS='):
                from packaging_contract import emit_progress
                emit_progress('source-preparation')
            print(message, flush=True)

        if args.github:
            repo = repository(args.github)
            checkout = work / 'checkout'
            url = 'https://github.com/' + repo + '.git'
            run(['git', '-c', 'core.hooksPath=NUL', '-c', 'protocol.file.allow=never',
                 'clone', '--depth', '1', '--', url, str(checkout)], work)
            commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=checkout, text=True).strip()
            expected_commit = getattr(args, 'expected_commit', None)
            if expected_commit and commit.lower() != expected_commit.lower():
                raise ValueError('GitHub kaynağı ön izlemeden sonra değişti. Kaynağı yeniden kontrol edin.')
            print('GitHub commit doğrulandı: ' + commit, flush=True)
            source_git = {'commit_verified': True, 'commit_sha': commit}
            from project_roots import resolve_project_root
            metadata_root = checkout if getattr(args, 'component', None) is not None else resolve_project_root(checkout)
        elif is_zip:
            metadata_root = unpack_project(local, work)
        elif local.is_file():
            if getattr(args, 'component', None) is not None:
                raise ValueError('Tek kaynak dosyasında uygulama bileşeni seçilemez.')
            source.mkdir()
            shutil.copy2(local, source / local.name)
        else:
            from project_roots import resolve_project_root
            metadata_root = local if getattr(args, 'component', None) is not None else resolve_project_root(local)
        if metadata_root is not None:
            if getattr(args, 'component', None) is not None:
                from source_components import component_directory
                metadata_root = component_directory(metadata_root, args.component)
            copy_project(metadata_root, source, progress=source_progress)
        if not args.github and metadata_root is not None:
            from local_source_prepare import _git_evidence
            source_git = _git_evidence(metadata_root)
            if source_git['commit_verified']:
                commit = source_git['commit_sha']
                print('GitHub commit doğrulandı: ' + commit, flush=True)
        check_cancel(args)
        print('[2] Proje türünü ve yapılandırmayı kontrol et', flush=True)
        from technology_detection import detect_project
        detected = detect_project(source)
        technology = detected['primary']
        if technology == 'unknown' and any(source.glob('*.py')):
            technology = 'python'
        profile = {}
        if (source / 'RELEASE-INFO.json').is_file():
            from source_manifest_readers import local_profile
            from technology_detection import _project_files
            profile = local_profile(source, {p.relative_to(source).as_posix() for p in _project_files(source)})
        from source_windows_recipe import discover as discover_windows_recipe
        # Source-owned recipes take priority over legacy name-bound recipes,
        # including multi-component applications and non-catalog projects.
        # Test-only runs use the same read-only discovery without approving or
        # executing a build script.
        custom_recipe = (discover_windows_recipe(source)
                         if args.package_format in ('setup', 'auto') else None)
        from project_windows_payload import discover as discover_payload
        payload_recipe = (discover_payload(source)
                          if not custom_recipe and args.package_format in ('setup', 'auto')
                          and (not profile.get('composite') or (source / 'windows-build.json').is_file()) else None)
        # The expert test receipt belongs to the immutable ORIGINAL source,
        # before private Inno Setup release metadata is rewritten. Capture the
        # full original manifest as well for a checked transformation ledger.
        from local_source_prepare import _file_manifest
        original_source_files, _ = _file_manifest(source)
        original_source_hash = _source_fingerprint(original_source_files)
        if inspect_only:
            from source_manifest_readers import local_profile
            identity_hints = profile or local_profile(source, set(original_source_files))
            print('SOURCE_INSPECTED=' + json.dumps({
                'technology': identity_hints.get('technology') or technology,
                'source_version': identity_hints.get('version', ''),
                'recipe': identity_hints.get('recipe', ''),
                'commit': commit, 'sha256': original_source_hash,
            }, ensure_ascii=False), flush=True)
            return 0
        from project_test_receipts import verified_receipt
        preexisting_test_receipt, preexisting_test_reason = (None, '')
        if not test_only:
            preexisting_test_receipt, preexisting_test_reason = verified_receipt(source)
        # Every composite project must bring its own inspectable Windows recipe.
        # An application name or historical profile can never select a compiler.
        if profile.get('composite') and not (test_only or custom_recipe or payload_recipe):
            raise ValueError(
                'Çok bileşenli proje için uygulamadan bağımsız, doğrulanabilir '
                'bir Windows derleme tarifi bulunamadı. '
                'installer/build-windows.ps1 ve eşleşen Inno Setup tanımını '
                'kontrol edin. Uygulamaya özel eski derleyiciler kullanılmaz.')
        target_version = None
        original_installer = None
        if (custom_recipe or payload_recipe) and getattr(args, 'managed_jobs', None) is None:
            args.managed_jobs = getattr(args, 'source_recipe_jobs', None)
        if custom_recipe:
            technology = 'source-windows-setup'
            # The package form is authoritative for display identity. Use
            # source metadata only if the user did not supply that field.
            args.name = package_name(args.name or custom_recipe['name'])
            args.publisher = args.publisher or custom_recipe['publisher']
            args.version = args.version or custom_recipe['version']
            args.app_id = custom_recipe['app_id'] or getattr(args, 'app_id', '')
            # User-selected release version is authoritative for supported recipes.
            # Resolve before fingerprinting and before running tests or compilers.
            if args.version and not test_only:
                from source_windows_recipe import retarget_release, target_version_argument
                target_version = target_version_argument(source, custom_recipe, args.version)
                if (customization or approved_setup) and target_version is None:
                    original_installer = (custom_recipe, (source / custom_recipe['installer']).read_bytes())
                custom_recipe, args._recipe_version_env = retarget_release(
                    source, custom_recipe, args.version, os.environ)
            if not test_only:
                from source_windows_recipe import retarget_identity
                custom_recipe = retarget_identity(
                    source, custom_recipe, args.name, args.publisher,
                    {**os.environ, **getattr(args, '_recipe_version_env', {})})
        # Compile-time customization is applied only to the private copied
        # source, after binding the authoritative user-selected version.
        if payload_recipe:
            technology = 'source-windows-setup'
            if customization.get('uninstall_data', 'recipe') != 'recipe' and not payload_recipe['uninstall_data_files']:
                raise ValueError('Kaldırma tercihi için proje, kullanıcıya ait veri dosyalarını bildirmeli.')
        if customization:
            if custom_recipe and not test_only:
                from inno_package_customization import apply as apply_inno_customization
                custom_recipe, args._recipe_version_env = apply_inno_customization(
                    source, custom_recipe, customization,
                    {**os.environ, **getattr(args, '_recipe_version_env', {})},
                    retarget_output=original_installer is None)
            elif not test_only:
                # PackPilot-generated Inno recipes are adapted at creation time.
                errors = validate_settings(customization, adapter='inno-payload' if payload_recipe else 'inno')
                if errors:
                    raise ValueError('Bu kaynak için seçilen paket seçenekleri desteklenmiyor: ' + '; '.join(errors))
        if detected['issues']:
            raise ValueError(detected['issues'][0])
        files, _ = _file_manifest(source)
        source_hash = _source_fingerprint(files)
        print(f'Algılanan teknoloji: {technology}', flush=True)
        from project_technology_label import local_label
        # Inno Setup describes *how the source is packaged*, not its framework.
        # A profile filled from setup.iss must never override real source evidence.
        primary_label = local_label(source, detected['primary'])
        profile_label = profile.get('technology') or ''
        if (primary_label in {'Teknoloji belirlenemedi', 'Birden fazla teknoloji'}
                and profile_label and profile_label not in {'Windows · Inno Setup', 'Teknoloji belirlenemedi'}):
            technology_label = profile_label
        elif primary_label != 'Teknoloji belirlenemedi':
            technology_label = primary_label
        else:
            technology_label = 'Windows · Inno Setup' if (custom_recipe or payload_recipe) else primary_label
        print('PROJECT_TECHNOLOGY='+json.dumps({'label':technology_label},ensure_ascii=False),flush=True)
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
        tool_temp = work / 'tool-tmp'
        tool_temp.mkdir()
        env.update(TEMP=str(tool_temp), TMP=str(tool_temp))
        if technology == 'dotnet':
            env.setdefault('DOTNET_CLI_HOME', str(work / 'dotnet-home'))
        if custom_recipe:
            env.update(getattr(args, '_recipe_version_env', {}))
        if custom_recipe or payload_recipe:
            env['PSModuleAnalysisCachePath'] = str(work / 'powershell-module-cache')
        self_payload = payload_recipe and all((source / item).is_file() for item in (
            'packpilot_package.py', 'tools/build_packpilot_payload.py', 'frozen_cli.py'))
        if self_payload and (not test_only or getattr(args, 'preflight_build', False)):
            env['PILOTAGE_BUILD_PYTHON'] = preflight_packpilot_build(source, work, env, require_tests=test_only)
        if payload_recipe and not getattr(sys, 'frozen', False) and not env.get('PILOTAGE_BUILD_PYTHON'):
            env['PILOTAGE_BUILD_PYTHON'] = sys.executable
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
                    response = getattr(args, 'input_response_file', None)
                    print('PROJECT_INPUT_REQUIRED=' + json.dumps({'filename': filename, 'fields': missing,
                          'waiting': response is not None}), flush=True)
                    if response is None:
                        raise ValueError(f'{filename} dosyası gerekli. Eksik alanlar: ' + ', '.join(missing))
                    from live_project_input import wait_for_config
                    selected = wait_for_config(response, missing, lambda: check_cancel(args))
                    current_files, _ = _file_manifest(source)
                    if _source_fingerprint(current_files) != source_hash:
                        raise ValueError('Dosya beklenirken çalışma kaynağı değişti.')
                    env.update(selected_values(selected, names))
                    print('PROJECT_INPUT_RESUMED=Yapılandırma doğrulandı; aynı çalışma alanında devam ediliyor.', flush=True)
        if test_only:
            from operation_control import bind
            bind(source=source, job=None)
            if getattr(args, 'reuse_test_evidence', False) and verified_receipt(source)[0] is not None:
                print('PROJECT_TESTS_PASSED=Mevcut kaynak ve test ortamı doğrulandı.', flush=True)
                print('PROJECT_TEST_EVIDENCE=Geçerli test kanıtı tekrar kullanıldı.', flush=True)
                return 0
            if getattr(args, 'preflight_build', False) and allows_compiled_test_gate(source):
                print('PROJECT_TESTS_DEFERRED=Tanımlı EXE davranış testleri derleme sonrası zorunlu.', flush=True)
                return 0
            from project_test_receipts import describe_inputs
            test_baseline_inputs = describe_inputs(source)
            test_baseline_files, _ = _file_manifest(source)
            tested = planned_project_checks(source, env, work=work)
            if tested is not True:
                raise ValueError('Test tarifi bulunamadı.' if tested is None else 'Proje testleri başarısız.')
            check_cancel(args)
            from project_test_receipts import record_success
            record_success(source, baseline_inputs=test_baseline_inputs,
                           baseline_files=test_baseline_files)
            print('PROJECT_TEST_EVIDENCE=Başarılı test kanıtı kaydedildi.', flush=True)
            return 0
        # Expert Mode has a mandatory test gate, but navigation itself remains free.
        # Automatic Mode may keep its existing in-pipeline test execution.
        # Do NOT query the receipt against the retargeted private source. The
        # baseline was verified against the original SHA-256 and test recipe.
        args._source_test_receipt = preexisting_test_receipt
        evidence_reason = preexisting_test_reason
        args._preverified_source_tests = args._source_test_receipt is not None
        compiled_gate_required = False
        if args._preverified_source_tests:
            if args._source_test_receipt['inputs']['source_sha256'] != original_source_hash:
                raise ValueError('Test kanıtı özgün kaynak parmak iziyle eşleşmiyor.')
            from generic_job_evidence import validate_source_test_transform
            authorized = (custom_recipe['installer'],) if custom_recipe else ()
            validate_source_test_transform(original_source_files, files, authorized)
        if args._preverified_source_tests:
            print('PROJECT_TEST_EVIDENCE_REUSED=Kaynak testleri önceki aşamada geçti; aynı sonuç kullanılıyor.', flush=True)
        elif getattr(args, 'require_test_evidence', False):
            compiled_gate_required = allows_compiled_test_gate(source)
            if not compiled_gate_required:
                raise ValueError('Test Merkezi başarı kanıtı gerekli. ' + evidence_reason)
        from generic_windows_setup import choose_icon, resolve_version, installer_compiler, create_installer
        args.version = resolve_version(source, args.version,
                                       git_root=metadata_root if source_git['commit_verified'] else None)
        from packaging_contract import identity, emit_progress
        source_url = 'https://github.com/' + repository(args.github) if args.github and custom_recipe else ''
        app_id = getattr(args, 'app_id', '')
        fallback_app_id = ''
        if payload_recipe and payload_recipe['neutral']:
            app_id = payload_recipe['app_id'] or app_id
        if not app_id and local is not None and not getattr(args, 'project_url', ''):
            from uuid import NAMESPACE_URL, uuid5
            fallback_app_id = str(uuid5(NAMESPACE_URL, 'windows-build:' + os.path.normcase(str(local))))
        args.delivery_identity = identity(source, args.name, args.version, args.publisher,
                                          repository(args.github) if args.github and not custom_recipe else None,
                                          project_url=source_url or getattr(args, 'project_url', ''),
                                          app_id=app_id,
                                          license_file=getattr(args, 'license_file', None),
                                          allow_missing_url=bool(local or custom_recipe or payload_recipe),
                                          prefer_publisher=bool(approved_setup), fallback_app_id=fallback_app_id)
        args.publisher = args.delivery_identity['publisher']
        args.delivery_identity['source_technology']=technology_label
        if customization and not custom_recipe:
            args.delivery_identity['package_customization'] = customization
        if approved_setup and not custom_recipe:
            args.delivery_identity['approved_setup'] = approved_setup
        if payload_recipe:
            args.delivery_identity['uninstall_data_files'] = payload_recipe['uninstall_data_files']
        if custom_recipe:
            # The Build action already authorizes the discovered plan. Do not
            # request a second interactive approval for the same local action.
            # Pin the plan to this prepared, immutable source snapshot.
            print('SOURCE_RECIPE_DISCOVERED=' + json.dumps(custom_recipe, ensure_ascii=False), flush=True)
            current_files, _ = _file_manifest(source)
            if _source_fingerprint(current_files) != source_hash:
                raise ValueError('Windows tarifi keşfinden sonra kaynak değişti.')
        managed = None
        if getattr(args, 'managed_jobs', None) is not None:
            from generic_job_evidence import begin, ACTIVE
            managed = begin(args.managed_jobs, source, args.version, technology, args.delivery_identity)
            _RECOVERY_JOB.set(managed['job'])
            if custom_recipe:
                managed['expected_artifact'] = custom_recipe['artifact']
            ACTIVE.set(managed)
            if getattr(args, '_preverified_source_tests', False):
                from generic_job_evidence import reused_test_passed
                reused_test_passed(args._source_test_receipt,
                                   baseline_files=original_source_files,
                                   authorized_installers=(custom_recipe['installer'],) if custom_recipe else ())
        from operation_control import bind
        bind(source=source, job=managed['job'] if managed else None)
        if technology not in {'browser-extension', 'web', 'node', 'source-windows-setup'}:
            from generic_windows_setup import FALLBACK_ICON
            if choose_icon(source, args.icon) == FALLBACK_ICON:
                from project_brand_icon import prepare_automatic_icon
                args.icon = prepare_automatic_icon(source, work)
            else:
                from windows_icon import prepare_icon
                args.icon = prepare_icon(choose_icon(source,args.icon),work/'selected-application-icon.ico')
        print('PACKAGE_IDENTITY=' + json.dumps(
            {key: value for key, value in args.delivery_identity.items() if key != 'approved_setup'},
            ensure_ascii=True), flush=True)
        from executable_tests import read_contract
        args.compiled_test_evidence = None
        args.compiled_test_contract_sha256 = (sha256(source / 'pilotage-executable-tests.json')
                                              if read_contract(source) is not None else None)
        if custom_recipe and args.compiled_test_contract_sha256:
            raise ValueError('Bu Windows tarifi derlenmiş uygulama test sözleşmesini çalıştıramıyor.')
        if args.entry and technology != 'python' and not (custom_recipe or payload_recipe):
            raise ValueError('Başlangıç dosyası yalnız Python projelerinde seçilebilir.')
        if args.recipe and technology != 'dotnet' and not (custom_recipe or payload_recipe):
            raise ValueError('Bu arayüzde --recipe yalnız .NET proje seçimi için destekleniyor.')
        is_python = not (custom_recipe or payload_recipe) and bool(args.entry or selected_entry or technology == 'python')
        args.build_tools = []
        compiler = installer_compiler(args.package_format) if is_python else None
        if compiler:
            args.build_tools.append({'tool': 'Inno Setup', 'path': str(compiler)})
        if (customization or approved_setup) and not (custom_recipe or is_python) and technology in ('browser-extension', 'web', 'node', 'nextjs'):
            raise ValueError('Bu teknoloji Windows Setup özelleştirmelerini desteklemiyor.')
        if customization and is_python and compiler is None:
            raise ValueError('Kurulum tercihleri için Inno Setup gerekli; taşınabilir EXE üzerinde kurulum ayarı uygulanamaz.')
        if is_python and not compiler and args.package_format == 'auto':
            print('Inno Setup bulunamadı. Taşınabilir Windows EXE hazırlanıyor.', flush=True)
        print('[3] Proje hazırlığı ve testler', flush=True)
        if custom_recipe:
            from source_windows_recipe import build as build_windows_recipe, find_tools, installer_application
            tools = find_tools()
            args.build_tools.extend({'tool': name, 'path': path} for name, path in tools.items())
            print('[4] Kaynaktan keşfedilen Windows tarifi çalıştırılıyor', flush=True)
            emit_progress('technology-build')
            artifact = build_windows_recipe(
                source, custom_recipe, env, run=run_source_windows_recipe, tools=tools,
                preverified_tests=bool(getattr(args, '_preverified_source_tests', False)),
                signing_config=getattr(args, 'signing_config', None),
                signing_app=getattr(args, 'signing_app', None),
                recovery_dir=managed['job'] if managed is not None else None,
                package_version=args.version, target_version=target_version,
                original_installer=original_installer, approved_setup=approved_setup)
            args.delivery_identity['format'] = 'setup'
            args.delivery_identity['installer_preferences_applied'] = True
            application = installer_application(source, source / custom_recipe['installer'])
            if application is not None:
                from packaging_contract import pe_architecture
                args.delivery_identity['architecture'] = pe_architecture(application)
            if managed is not None:
                from generic_job_evidence import record_build_generated_changes
                record_build_generated_changes(managed)
            tested = completed_project_checks(args, source, env)
        elif payload_recipe:
            from project_windows_payload import build as build_payload
            compiler = installer_compiler('setup')
            args.build_tools.append({'tool': 'Inno Setup', 'path': str(compiler)})
            print('[4] Uygulama dosyaları hazırlanıyor', flush=True)
            executable, payload = build_payload(source, payload_recipe, args.version, env,
                                                run=run_source_windows_recipe)
            run_compiled_tests(args, source, executable, work, env)
            tested = completed_project_checks(args, source, env)
            artifact = create_installer(work, executable, payload, args.name, args.version,
                                        args.publisher, choose_icon(source, args.icon), compiler,
                                        metadata=args.delivery_identity, cancelled=_CANCELLED.get())
        elif is_python:
            if local is not None and local.is_dir():
                args.changed_project_files = local_git_changes(local)
            entry = choose_entry(source, args.entry or selected_entry or (local.name if local and local.is_file() and not is_zip else None))
            _RECOVERY_PLAN.set({'engine': 'PyInstaller', 'output_kind': 'python-executable-candidate'})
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
                payload = getattr(args, 'pilotage_installed_payload', None)
                if payload is not None and artifact.parent.resolve() != payload.resolve():
                    shutil.copy2(artifact, payload / artifact.name)
                artifact = create_installer(work, artifact, payload, args.name, args.version,
                                            args.publisher, choose_icon(source, args.icon), compiler,
                                            metadata=getattr(args, 'delivery_identity', None), cancelled=_CANCELLED.get())
        elif technology == 'browser-extension':
            if args.package_format == 'setup':
                raise ValueError('Tarayıcı eklentisi için ZIP paketi seçin.')
            artifact, tested = extension_build(args, work, source, files), None
        else:
            artifact = planned_build(args, work, source, env)
            tested = None
        if (customization or approved_setup) and not args.delivery_identity.get('installer_preferences_applied'):
            raise ValueError('Bu derleme, onaylanan kurulum ayarlarıyla Windows Setup üretmedi.')
        _RECOVERY_ARTIFACT.set(artifact)
        check_cancel(args)
        if artifact.suffix.lower() == '.exe':
            verify_windows_pe(artifact)
        else:
            with zipfile.ZipFile(artifact) as archive:
                if archive.testzip() is not None:
                    raise ValueError('Paket arşivi doğrulanamadı.')
        from packaging_contract import measured_sha256, delivery_evidence
        digest = measured_sha256(artifact)
        print('BUILD_TOOLS=' + json.dumps(args.build_tools, ensure_ascii=False), flush=True)
        if not is_python and technology not in {'browser-extension', 'source-windows-setup'}:
            tested = completed_project_checks(args, source, env)
            check_cancel(args)
        if compiled_gate_required and not (args.compiled_test_evidence or {}).get('passed'):
            raise ValueError('Bu derleme motoru zorunlu EXE davranış testini doğrulayamadı.')
        if tested is None:
            print('PROJECT_TESTS_SKIPPED=Tanımlı test bulunamadı.', flush=True)
        print('[5] Paket ve dosya özeti doğrulanıyor', flush=True)
        if artifact.suffix.lower() == '.exe':
            from packaging_contract import verify_pe_metadata
            compiled_identity = args.delivery_identity
            compiled_metadata = verify_pe_metadata(artifact, compiled_identity)
        else:
            compiled_metadata = None
        from packaging_contract import capabilities
        adapter_contract = capabilities(technology)
        print('ADAPTER_DELIVERY_CONTRACT=' + json.dumps(adapter_contract), flush=True)
        delivery = delivery_evidence(artifact, args.delivery_identity, technology,
                                     setup=args.delivery_identity.get('format') == 'setup' or technology == 'electron')
        if tested is False:
            raise ValueError('Proje testleri başarısız; teslim engellendi.')
        target_dir = new_directory(output, args.name + '-')
        arch = delivery['architecture'] or 'any'
        kind = delivery['format'].capitalize()
        filename = f'{args.name}-{args.version}-{kind}-{arch}{artifact.suffix}'
        if delivery['format'] == 'setup':
            from generic_test_receipt import setup_delivery_filename
            if customization:
                delivery['package_customization'] = customization
            filename = setup_delivery_filename(delivery, args.version)
        target = target_dir / filename
        shutil.copy2(artifact, target)
        if sha256(target) != digest:
            raise ValueError('Çıktı dosyası derlenen EXE ile eşleşmiyor.')
        receipt_dir = output / '.pilotage-receipts'
        if _path_has_link_component(receipt_dir):
            raise ValueError('Teslim kaydı yolu bağlantı içeremez.')
        receipt_dir.mkdir(exist_ok=True)
        receipt_path = receipt_dir / (target_dir.name + '.json')
        receipt_data = {
            'schema': 2, 'artifact': target.name, 'sha256': digest,
            'delivery': delivery, 'source_git': source_git,
            'compiled_metadata': compiled_metadata, 'adapter_contract': adapter_contract,
            'architecture_evidence': {
                'application_pe_architecture': (getattr(args, 'application_metadata', None) or {}).get('pe_machine_architecture'),
                'setup_launcher_pe_architecture': (compiled_metadata or {}).get('pe_machine_architecture') if delivery['format'] == 'setup' else None,
                'target_install_architecture': delivery.get('architecture'),
                'note': 'Setup çalıştırıcısının mimarisi ile kurulan uygulamanın hedef mimarisi farklı olabilir.'},
            'application_metadata': getattr(args, 'application_metadata', None),
            'source_sha256': source_hash, 'github_commit': commit,
            'source_component': getattr(args, 'component', None),
            'tests_passed': tested, 'technology': technology,
            'version': args.version, 'publisher': args.publisher,
            'signed': True if delivery['signature_status'] == 'valid' else False if delivery['signature_status'] in {'unsigned', 'not-applicable'} else None, 'published': False,
            'runtime_smoke_passed': getattr(args, 'runtime_smoke_passed', None),
            'installation_verified': None,
            'build_tools': args.build_tools,
            'project_test_plan': getattr(args, 'project_test_plan', []),
            'compiled_test_evidence': getattr(args, 'compiled_test_evidence', None),
            'python_startup_checks': getattr(args, 'python_startup_checks', None),
            'runtime_payload_evidence': getattr(args, 'runtime_payload_evidence', None),
            'derived_input_evidence': getattr(args, 'derived_input_evidence', None),
        }
        if managed is not None:
            from generic_job_evidence import finish
            job = finish(managed, target, receipt_data, tested=tested)
            receipt_data['managed_job'] = str(job)
            print('GENERIC_JOB_VERIFIED=' + json.dumps({'job': str(job),
                'source_sha256': source_hash, 'test_evidence_recorded': bool(tested is True and managed['checks']),
                'release_eligible': False}, ensure_ascii=False), flush=True)
        write(receipt_path, receipt_data, exclusive=True)
    receipt_data['cleanup'] = cleanup_status
    write(receipt_path, receipt_data)
    print('FINAL_OUTPUT_VERIFIED=' + json.dumps({'artifact': str(target), 'sha256': digest}, ensure_ascii=False))
    return report_completion(delivery, cleanup_status)


def report_completion(delivery, cleanup_status):
    complete = cleanup_status.get('status') == 'completed'
    prefix = 'TAMAMLANDI: ' if complete else 'KISMEN_TAMAMLANDI: '
    print(prefix + 'Paket oluşturuldu — kurulum ve açılış doğrulaması bekliyor. Paket bütünlüğü doğrulandı; imza durumu: ' + delivery['signature_status']
          + '; temizlik: ' + cleanup_status['status'] + '; kurulum doğrulanmadı.', flush=True)
    return 0 if complete else 2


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
        probe = run([*command, '-c', check],
                    work, env=env, capture_output=True, encoding='utf-8', timeout=20)
        interpreter = probe.stdout.strip()
        if not interpreter or not Path(interpreter).is_file():
            raise ValueError('Derleme Python’unun tam yolu belirlenemedi.')
        print('Derleme Python’u: ' + interpreter, flush=True)
        run([interpreter, '-c', PROBE, str(source / 'requirements.txt')], work, env=env, timeout=30)
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise ValueError('PackPilot derleme ön kontrolü başarısız. Gerekli Araçlar’da seçilen Python’a '
                         'requirements-test.txt bağımlılıklarını kurun. Python: ' + command[0]) from exc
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


def python_build(args, work, source, entry, *, payload_only=False):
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
    verified_build_work('python-build-tools-verified', 0., .05, 'Python ve PyInstaller doğrulandı')
    print('Python başlangıç dosyası: ' + str(entry.relative_to(source)), flush=True)
    env = {**os.environ, 'PYTHONPATH': str(source)}
    dependencies = work / 'dependencies'
    requirements = source / 'requirements.txt'
    use_installed = getattr(args, 'use_installed_dependencies', False)
    if requirements.is_file() and use_installed:
        from installed_dependencies import PROBE
        run([*python_cmd, '-c', PROBE, str(requirements)], source, env=env, timeout=30)
    elif requirements.is_file():
        run([*python_cmd, '-m', 'pip', 'install', '--target', str(dependencies),
             '-r', str(requirements)], source, env=env)
        env['PYTHONPATH'] += os.pathsep + str(dependencies)
    args.python_startup_checks = python_startup_checks(python_cmd, source, entry, work, env)
    verified_build_work('python-startup-verified', .05, .10, 'Python başlangıç kontrolleri geçti')
    check_cancel(args)
    # Keep build-time startup, inferred behavior and EXE checks; avoid repeating
    # pytest already passed for the identical source and test environment.
    tested = None if payload_only else python_project_checks(
        python_cmd, source, entry, env, work, args,
        include_pytest=not getattr(args, '_preverified_source_tests', False))
    if tested is False:
        raise ValueError('Proje testleri başarısız; kurulum üretimi ve teslim engellendi.')
    if tested is None and getattr(args, '_preverified_source_tests', False):
        # No duplicate pytest command was launched; the verified source-test
        # receipt is still the evidence for the project's Test stage.
        tested = True
    print('[4] Windows EXE oluşturuluyor', flush=True)
    dist = work / 'dist'
    # PackPilot's frozen CLI invokes child tools; keep the complete runtime
    # directory beside the launcher instead of rebuilding a self-extracting EXE.
    is_pilotage = all((source / name).is_file() for name in
                      ('main.py', 'visual_identity.py', 'frozen_cli.py', 'generic_exe.py'))
    command = [*python_cmd, '-m', 'PyInstaller', '--noconfirm', '--clean',
               '--onedir' if is_pilotage else '--onefile',
               '--name', args.name, '--distpath', str(dist),
               '--workpath', str(work / 'build'), '--specpath', str(work)]
    if requirements.is_file() and not use_installed:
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
        for name in ('VERSION.txt', 'PACKAGE_INFO.json', 'packpilot-package.json', 'pilotage-package.json',
                     'update-policy.json', 'package-pilotage-update.pub'):
            item = source / name
            if item.is_file() and not item.is_symlink():
                shutil.copy2(item, payload / name)
        (payload / 'VERSION.txt').write_text(args.version + '\n', encoding='utf-8')
        identity_file = payload / 'PACKAGE_INFO.json'
        if identity_file.is_file():
            data = json.loads(identity_file.read_text(encoding='utf-8-sig'))
            data['version'] = args.version
            identity_file.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        # Use the normal Setup; a separate updater executable is not required.
        args.delivery_identity['install_scope'] = 'current-user'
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
    from windows_icon import prepare_icon
    windows_icon = prepare_icon(choose_icon(source, args.icon), work / 'application-multisize.ico')
    command += ['--icon', str(windows_icon),
                '--version-file', str(write_version_info(work / 'version-info.txt', args.name,
                                                        args.version, args.publisher,
                                                        description=getattr(args, 'delivery_identity', {}).get('description'),
                                                        url=getattr(args, 'delivery_identity', {}).get('url', '')))]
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
    milestones = PyInstallerMilestones()
    run_owned_command_streaming([*command, str(entry)], cwd=source, env={
        **build_env, 'PYTHONUTF8': '1', 'PYTHONIOENCODING': 'utf-8'},
        timeout=3600, cancelled=_CANCELLED.get(), on_line=milestones.accept)
    result = (dist / args.name / (args.name + '.exe') if is_pilotage
              else dist / (args.name + '.exe'))
    verify_windows_pe(result)
    if is_pilotage:
        # The common Inno builder copies this directory as a verified tree.
        args.pilotage_installed_payload = result.parent
    # The EXE share is earned only after checking the actual PE artifact.
    verified_build_work('python-exe-created', .57, .13, 'PyInstaller EXE oluşturuldu ve PE doğrulandı')
    if getattr(args,'delivery_identity',None):
        from native_metadata import ensure_generated_identity
        args.application_metadata=ensure_generated_identity(result,args.delivery_identity,windows_icon,work_root=work)
    digest = sha256(result)
    verified_build_work('python-exe-metadata', .70, .10, 'EXE kimliği ve dosya özeti doğrulandı')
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
    run_compiled_tests(args, source, result, work, env)
    if tested is None and getattr(args, 'compiled_test_evidence', None):
        tested = True
    check_cancel(args)
    if sha256(result) != digest:
        raise ValueError('EXE, proje testleri sırasında değişti.')
    verified_build_work('python-validation-passed', .80, .20, 'Çalıştırma ve proje test kontrolleri tamamlandı')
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
        # Build-gating project tests stop at first failing case; the independent
        # Test Center may continue to collect every failure by operator choice.
        pytest_args = ['-v', '--tb=short', '--show-capture=no', '--maxfail=1', 'tests',
                       '-p', 'packaging_test_progress']
        shutil.copy2(Path(__file__).with_name('packaging_test_progress.py'), work / 'packaging_test_progress.py')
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
        check_cancel(args)
        emit(f'Proje davranış testi çalıştırılıyor: {name} · {path}')
        try:
            run(command, source, env={**env, 'PYTHONUNBUFFERED': '1'},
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
    verified_build_work('extension-manifest-verified', 0., .15, 'Manifest V3 ve dosya bağımlılıkları doğrulandı')
    target = work / (args.name + '.zip')
    with zipfile.ZipFile(target, 'x', compression=zipfile.ZIP_DEFLATED) as archive:
        for index, name in enumerate(sorted(names), 1):
            archive.write(source / name, name)
            emit_progress('extension-files-archived', index, len(names), 'files',
                          work_offset=.15, work_share=.70)
    with zipfile.ZipFile(target) as verified:
        if verified.testzip() is not None or set(verified.namelist()) != names:
            raise ValueError('Eklenti ZIP bütünlüğü doğrulanamadı.')
    verified_build_work('extension-archive-verified', .85, .15, 'Eklenti ZIP bütünlüğü doğrulandı')
    return target


def planned_build(args, work, source, env):
    from generic_build_plan import plan_candidate
    planned = plan_candidate(source, work, selected_recipe=getattr(args, "recipe", None))
    kind = planned['output_kind']
    if not planned['issues'] and kind:
        _RECOVERY_PLAN.set({'engine': planned['engine'], 'output_kind': kind})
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
    if planned['engine'] == 'Next.js + Electron':
        from next_electron_adapter import build
        return build(args,work,source,env,runner=run,cancelled=_CANCELLED.get())
    if args.window:
        raise ValueError('Konsol penceresi seçeneği yalnız Python projelerinde geçerli.')
    windows_payload = kind in {'dotnet-publish-directory-candidate', 'cpp-build-directory-candidate'}
    launch_check = read_launch_check(source) if windows_payload else None
    java_recipe = None
    if kind == 'java-package-candidate':
        from java_windows_adapter import recipe
        java_recipe = recipe(source, args.package_format)
    if args.package_format == 'setup' and not windows_payload and kind not in {'electron-installer-candidate', 'java-package-candidate'}:
        raise ValueError('Bu proje türü Windows kurulum dosyası üretmiyor. Otomatik paket seçin.')
    from generic_windows_setup import choose_icon, create_installer, installer_compiler
    compiler = installer_compiler(args.package_format) if windows_payload else None
    if compiler:
        args.build_tools.append({'tool': 'Inno Setup', 'path': str(compiler)})
    if windows_payload and not compiler and args.package_format == 'auto':
        print('Inno Setup bulunamadı. EXE ve destek dosyaları ZIP olarak hazırlanıyor.', flush=True)
    print(f"[4] Paket oluşturuluyor · {planned['engine']}", flush=True)
    from packaging_contract import emit_progress
    emit_progress('technology-build')
    resolved_commands = {item['tool']: item['path'] for item in tool_status['found']}
    if planned['engine'] == 'JDK':
        (work / 'java-classes').mkdir()
        (source / 'target').mkdir()
    from generic_job_evidence import ACTIVE
    source_tests_pending = ACTIVE.get() is not None
    for step_index, command in enumerate(planned['steps'], start=1):
        check_cancel(args)
        dependency_step = len(command) > 1 and command[1] == 'ci' and Path(command[0]).stem.lower() == 'npm'
        if source_tests_pending and not dependency_step:
            _managed_prebuild_tests(args, source, env, resolved_commands)
            source_tests_pending = False
        if kind == 'dotnet-publish-directory-candidate' and command[:2] == ['dotnet','publish']:
            from native_metadata import dotnet_resource_switches
            command=[*command,*dotnet_resource_switches(args.delivery_identity,choose_icon(source,args.icon))]
        if command[0] == 'npx.cmd':
            command = [command[0], '--no-install', *command[1:]]
        command = [resolved_commands.get(command[0], command[0]), *command[1:]]
        run(command, source, env=env)
        # A command's successful exit is observable work; its internal
        # completion is unknown unless its own adapter supplies counters.
        emit_progress('recipe-command-' + str(step_index), 1, 1, 'steps',
                      work_offset=(step_index - 1) * .78 / len(planned['steps']),
                      work_share=.78 / len(planned['steps']))
    candidates = {
        'dotnet-publish-directory-candidate': [work / 'publish'],
        'cpp-build-directory-candidate': [work / 'cmake-build' / 'Release'],
        'electron-installer-candidate': [source / 'dist', source / 'out' / 'make'],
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
    verified_build_work('recipe-output-found', .78, .07, 'Tek ve güvenli proje çıktısı doğrulandı')
    if kind == 'electron-installer-candidate' and args.package_format != 'portable':
        from electron_windows_adapter import standard_setup
        def validate_electron(executable):
            launch = read_launch_check(source)
            if launch is not None:
                verify_exe_launch(executable, work, env, launch)
                args.runtime_smoke_passed = True
                args.runtime_payload_evidence['launch_tested'] = True
            run_compiled_tests(args, source, executable, work, env)
        standard = standard_setup(args, work, source, cancelled=_CANCELLED.get(),
                                  application_validator=validate_electron)
        if standard is not None:
            return standard
    # A Next.js standalone server needs static/public files alongside server.js.
    # Do not mistake a raw .next directory for a deployable standalone bundle.
    if kind == 'web-build-candidate' and folder.name == '.next' and (folder / 'standalone').is_dir():
        from runtime_payload_adapters import prepare_nextjs_standalone
        folder = prepare_nextjs_standalone(source, folder, work / 'nextjs-standalone-payload')
        print('NEXTJS_STANDALONE_RESOURCES_STAGED=public and .next/static', flush=True)
    # One shared, fail-closed integrity gate for the supported build adapters.
    if kind in ('electron-installer-candidate', 'dotnet-publish-directory-candidate',
                'web-build-candidate', 'cpp-build-directory-candidate', 'java-package-candidate'):
        from candidate_validation import verify_candidate
        adapter = ('electron' if kind == 'electron-installer-candidate' else
                   'dotnet' if kind == 'dotnet-publish-directory-candidate' else
                   'cpp' if kind == 'cpp-build-directory-candidate' else
                   'java' if kind == 'java-package-candidate' else
                   'nextjs' if (folder.name == '.next' or folder.name == 'nextjs-standalone-payload') else 'node')
        evidence = verify_candidate(folder, adapter, output_kind=kind)
        from runtime_payload_adapters import verify_runtime_payload
        runtime_evidence = (verify_runtime_payload(folder, adapter, source=source)
                            if adapter not in {'cpp', 'java'} else
                            {'status': 'integrity-only', 'runtime_verified': False, 'technology': adapter})
        args.runtime_payload_evidence = runtime_evidence
        print('RUNTIME_PAYLOAD_VERIFIED=' + json.dumps(runtime_evidence, ensure_ascii=False), flush=True)
        print('CANDIDATE_INTEGRITY_VERIFIED=' + json.dumps({
            'technology': adapter, 'file_count': evidence['file_count'],
            'inventory_sha256': evidence['inventory_sha256'],
            'release_eligible': False}, ensure_ascii=False), flush=True)
        verified_build_work('recipe-output-verified', .85, .10, 'Paket çıktısının bütünlüğü doğrulandı')
    if kind == 'electron-installer-candidate':
        if args.package_format == 'portable':
            raise ValueError('Bu Electron tarifi kurulum paketi üretir. Otomatik veya Windows kurulum dosyası seçin.')
        from electron_windows_adapter import standard_setup
        standard = standard_setup(args, work, source, cancelled=_CANCELLED.get())
        if standard is not None:
            return standard
        print('ADAPTER_LIMITATION=Mevcut Electron kurulum tarifi; ortak Inno deneyimi doğrulanmadı.', flush=True)
        from project_technology_label import electron_packager
        print('PACKAGING_TECHNOLOGY='+json.dumps({'label':'Electron','packager':electron_packager(source)},ensure_ascii=False),flush=True)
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
            files, _ = _file_manifest(folder)
        if launch_check is not None:
            check_cancel(args)
            verify_exe_launch(executable, work, env, launch_check)
            check_cancel(args)
            if _file_manifest(folder)[0] != files:
                raise ValueError('Açılış kontrolü sırasında derleme çıktısı değişti.')
            args.runtime_smoke_passed = True
            print('WINDOWS_RUNTIME_SMOKE_VERIFIED=EXE açılış kontrolü geçti.', flush=True)
        if getattr(args, 'compiled_test_contract_sha256', None):
            run_compiled_tests(args, source, executable, work, env)
        if compiler:
            check_cancel(args)
            return create_installer(work, executable, folder, args.name, args.version,
                                    args.publisher, choose_icon(source, args.icon), compiler,
                                            metadata=getattr(args, 'delivery_identity', None), cancelled=_CANCELLED.get())
    elif kind == 'java-package-candidate':
        if java_recipe is not None:
            from java_windows_adapter import build_image
            folder, executable = build_image(java_recipe, args, work, source, folder, runner=run)
            files, _ = _file_manifest(folder)
            launch = read_launch_check(source)
            if launch is not None:
                verify_exe_launch(executable, work, env, launch)
                args.runtime_smoke_passed = True
            run_compiled_tests(args, source, executable, work, env)
            java_compiler = installer_compiler(args.package_format)
            if java_compiler:
                return create_installer(work, executable, folder, args.name, args.version,
                                        args.publisher, choose_icon(source, args.icon), java_compiler,
                                        metadata=args.delivery_identity, cancelled=_CANCELLED.get())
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
    evidence = run_contract(source, executable, work, env, cancelled=_CANCELLED.get(),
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
            cancelled=_CANCELLED.get(), selected_python=env.get('PILOTAGE_BUILD_PYTHON'),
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
        self_suite = work is not None and all((source / name).is_file() for name in
                                              ('main.py', 'frozen_cli.py', 'generic_exe.py', 'tools/run_audit_tests.py'))
        selected_python = env.get('PILOTAGE_BUILD_PYTHON')
        if os.path.normcase(command[0]) == os.path.normcase(sys.executable):
            if selected_python:
                command = [selected_python, *command[1:]]
            elif getattr(sys, 'frozen', False):
                command = [*builder_python(), *command[1:]]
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
                cancelled=_CANCELLED.get(), on_line=lambda line: None)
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
            cancelled=_CANCELLED.get(), selected_python=env.get('PILOTAGE_BUILD_PYTHON'),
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


def verify_result(result, *, require_managed=False):
    return verified_result_receipt(result, require_managed=require_managed)[0]


def verified_result_receipt(result, *, require_managed=False):
    path = Path(result['artifact'])
    receipt_path = path.parent / 'paket-kaydi.json'
    if not receipt_path.exists():
        receipt_path = path.parent.parent / '.pilotage-receipts' / (path.parent.name + '.json')
    if _path_has_link_component(path) or _path_has_link_component(receipt_path):
        raise ValueError('Teslim veya kayıt yolu bağlantı içeremez.')
    receipt = json.loads(receipt_path.read_bytes())
    if (path.name != receipt['artifact'] or receipt['sha256'] != result['sha256']
            or path.is_symlink() or sha256(path) != receipt['sha256']):
        raise ValueError('Paket SHA-256 kaydıyla eşleşmiyor.')
    from generic_job_evidence import verify_delivery
    verify_delivery(path, receipt, required=require_managed)
    return path, receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--source', type=Path)
    source.add_argument('--github')
    parser.add_argument('--entry')
    parser.add_argument('--recipe', help='Kaynak içindeki açıkça seçilmiş derleme tarifi')
    parser.add_argument('--expected-commit')
    parser.add_argument('--component', help='Kaynak köküne göre seçilen uygulama bileşeni')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--test-only', action='store_true')
    mode.add_argument('--inspect-only', action='store_true')
    parser.add_argument('--preflight-build', action='store_true')
    parser.add_argument('--reuse-test-evidence', action='store_true')
    parser.add_argument('--require-test-evidence', action='store_true',
                        help='Uzman Modu: başarılı ve güncel Test Merkezi kanıtı olmadan derlemeyi başlatma')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--managed-jobs', type=Path, help='Ortak aday iş ve kanıt kayıtları için Jobs klasörü')
    parser.add_argument('--use-suite-source-identity', action='store_true',
                        help='Doğrulanmış Windows tarifinde kimliği kaynaktan al')
    parser.add_argument('--source-recipe-jobs', type=Path,
                        help='Kaynakta keşfedilen özel Windows tarifleri için Jobs klasörü')
    parser.add_argument('--name')
    parser.add_argument('--icon', type=Path)
    parser.add_argument('--publisher', default='')
    parser.add_argument('--version', default='')
    parser.add_argument('--project-url', default='')
    parser.add_argument('--app-id', default='', help='Önceki sürümün AppId değeri; yükseltmelerde korunmalı')
    parser.add_argument('--signing-config', type=Path, help='Kullanıcı onayıyla kaydedilen yerel Ed25519 anahtar kayıt dosyası')
    parser.add_argument('--signing-app', help='Katalogdan bağımsız, kayıtlı imza anahtarı kimliği')
    parser.add_argument('--license-file', type=Path)
    parser.add_argument('--package-format', choices=('auto', 'setup', 'portable'), default='auto')
    parser.add_argument('--delivery-mode', choices=('auto', 'delta', 'patch_exe', 'full', 'full_patch'), default='auto',
                        help='İstenen çıktı stratejisi; doğrulanmayan yamalar yerine sessizce Setup üretilemez')
    parser.add_argument('--customization-json', default=None, help='Doğrulanan JSON kurulum özelleştirmeleri')
    parser.add_argument('--approved-setup')
    parser.add_argument('--approved-setup-sha256')
    parser.add_argument('--window', action='store_true')
    parser.add_argument('--allow-build-tool-downloads', action='store_true',
                        help='Beyan edilen masaüstü araçlarını yalnız geçici çalışma alanında indir')
    parser.add_argument('--authorized', action='store_true')
    parser.add_argument('--use-installed-dependencies', action='store_true',
                        help='Mevcut Python bağımlılıklarını doğrula; pip kurulumu veya indirme yapma')
    parser.add_argument('--cancel-file', type=Path)
    parser.add_argument('--config-file', type=Path)
    parser.add_argument('--input-response-file', type=Path)
    try:
        args = parser.parse_args()
        if not (args.test_only or args.inspect_only) and (not args.output or not args.name):
            parser.error('Paketleme için --output ve --name gerekli')
        if args.expected_commit and (not args.github or not re.fullmatch(r'[0-9a-fA-F]{40}', args.expected_commit)):
            parser.error('--expected-commit, GitHub kaynağı ve 40 haneli SHA gerektirir')
        if not (args.test_only or args.inspect_only or args.preflight_build):
            from contract_job_runtime import generic_setup_gate
            generic_setup_gate(args.delivery_mode)
        return build(args) or 0
    except InterruptedError as exc:
        print(exc, file=sys.stderr)
        return 130
    except (OSError, ValueError, TypeError, AttributeError, RuntimeError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        if isinstance(exc, subprocess.CalledProcessError):
            print(f'PAKET_HATASI=Derleme, bağımlılık veya test komutu başarısız oldu (kod {exc.returncode}). Ayrıntı işlem günlüğünde.', file=sys.stderr)
        else:
            print(f'PAKET_HATASI={exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
